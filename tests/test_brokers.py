"""Broker accounts and file templates: whose file is whose, and how it is told. Every name, code and figure here is invented."""

import io
import sqlite3
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import importers, schema  # noqa: E402
from core.access import AccessError  # noqa: E402
from core.importers import broker  # noqa: E402
from core.ledger import Desk, EntryError, Row, create_owner, join  # noqa: E402
from core.schema import migrate  # noqa: E402
from core.store import Record  # noqa: E402
from test_store_access import Memory  # noqa: E402

DAY = date(2025, 5, 5)


@pytest.fixture
def desk():
    rec = Record(Memory(), migrate)
    rec.open()
    d = Desk(rec, create_owner(rec, "owner@example.com", "a long password"))
    fam = d.add_family("Rao")
    d.save_portfolio(fam, "Asha"), d.save_portfolio(fam, "Ravi")
    return d


def held(desk, pid):
    return [(c["broker"], c["code"]) for c in desk.clients(pid)]


def test_a_portfolio_has_accounts_with_several_brokers_and_a_code_has_one_portfolio(desk):
    desk.set_clients(1, [("Zerodha", "ab 1234"), ("Religare", "RX100"), ("", ""), ("Zerodha", "AB1234")])
    assert held(desk, 1) == [("Religare", "RX100"), ("Zerodha", "AB1234")]
    assert desk.account("zerodha", "ab1234") == 1 and desk.account("", "RX100") == 1 and desk.account("Religare", "AB1234") is None
    with pytest.raises(EntryError, match="Asha's already"):
        desk.add_client(2, "Zerodha", "AB1234")
    assert held(desk, 2) == [] and len(held(desk, 1)) == 2          # refused whole
    desk.add_client(2, "Third", "AB1234")                           # another broker may use the same code
    assert desk.account("Third", "AB1234") == 2 and desk.account("Zerodha", "AB1234") == 1 and desk.account("", "AB1234") is None
    for wrong in ([("", "Q9")], [("Zerodha", "a*b")]):
        with pytest.raises(EntryError):
            desk.set_clients(2, wrong)
    desk.set_clients(1, [("Religare", "RX100")])
    assert desk.account("Zerodha", "AB1234") is None


def test_a_broker_without_its_code_gives_way_to_the_code(desk):
    desk.set_clients(1, [("Zerodha", "")])
    assert held(desk, 1) == [("Zerodha", "")] and desk.account("Zerodha", "") is None
    desk.import_rows(1, [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))], "a", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    assert held(desk, 1) == [("Zerodha", "AB1234")]


def test_an_account_takes_its_trades_to_its_own_portfolio_and_is_not_forgotten(desk):
    desk.set_clients(1, [("Zerodha Broking Ltd", "AB1234")])
    row = [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))]
    with pytest.raises(EntryError, match="the account of Asha"):
        desk.import_rows(2, row, "a", "Zerodha tradebook", broker="Zerodha", account="ab1234")
    assert not desk.imports() and not desk.txns(2)
    m = desk.import_rows(1, row, "a", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    assert held(desk, 1) == [("Zerodha Broking Ltd", "AB1234")]             # the same broker, not one more
    assert (desk.imports()[0]["account"], desk.imports()[0]["upto"]) == ("AB1234", "2025-05-05")
    desk.undo_import(m)
    assert desk.account("Zerodha", "AB1234") == 1


def test_one_who_may_not_write_changes_no_account_and_sees_none_of_others(desk):
    desk.set_clients(1, [("Zerodha", "AB1234")])
    desk.set_clients(2, [("Religare", "RX100")])

    class Guard:
        def __getattr__(self, _):
            return lambda *a, **k: None
    code = desk.add_user("user@example.com", "user", [{"portfolio_id": 2, "can_read": 1, "can_write": 1}])
    user = Desk(desk.record, join(desk.record, Guard(), "user@example.com", code, "another password"))
    assert [c["code"] for c in user.clients()] == ["RX100"] and user.brokers() == ["Religare"] and user.account("Zerodha", "AB1234") is None
    with pytest.raises(AccessError):
        user.set_clients(1, [])
    with pytest.raises(EntryError, match="another portfolio's"):     # and is not told whose
        user.add_client(2, "Zerodha", "AB1234")


def test_what_was_remembered_before_is_carried_into_the_registry():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    for step in schema._STEPS[:6]:
        con.executescript(step)
    con.executescript("""PRAGMA user_version=6; INSERT INTO family VALUES (1,'F'); INSERT INTO broker VALUES (1,'Religare'),(2,'Old One');
        INSERT INTO portfolio (id,family_id,name,broker_id) VALUES (1,1,'A',1),(2,1,'B',2),(3,1,'C',NULL);
        INSERT INTO account VALUES ('Trade History Cash','RX1',1),('Religare trade book','RX1',1),('Zerodha tradebook','AB12',1),('Mine','M7',3);
        INSERT INTO asset (id,name) VALUES (1,'Alpha'); INSERT INTO alias VALUES ('Trade History Cash','ALPHA IND',1);
        INSERT INTO template VALUES ('a|b','Mine','{}');""")
    migrate(con)
    got = [(c["portfolio_id"], c["broker"], c["code"]) for c in Desk._clients(con)]
    assert sorted(got) == [(1, "Religare", "RX1"), (1, "Zerodha", "AB12"), (2, "Old One", ""), (3, "", "M7")]
    assert con.execute("SELECT source FROM alias").fetchone()[0] == "Religare trade book" and con.execute("SELECT broker FROM template").fetchone()[0] == ""


def test_the_code_is_found_in_the_files_name():
    find = broker.code_in_name
    assert find("0a1b2c3d-tradebook-AB1234-EQ.csv", "Zerodha tradebook", []) == "AB1234"
    assert find("RX7099_1798390968742.xlsx", "Religare trade book", []) == "RX7099"
    assert find("trades may q77 2026.csv", "Mine", ["Q77"]) == "Q77"
    assert find("trades 2026.csv", "Mine", ["Q77"]) == "" and find("Q77 and Q78.csv", "Mine", ["Q77", "Q78"]) == ""
    assert find("tradebook-EQUITY-EQ.csv", "Zerodha tradebook", []) == ""


def test_the_code_is_found_in_the_lines_and_two_clients_are_told_apart():
    def book(*codes):
        return pd.DataFrame([["Client Code", "Trade Date", "Symbol", "Buy/Sell", "Qty", "Price"],
                             *[[c, "05/05/2025", "ALPHA", "Buy", 1, 10] for c in codes]]).to_csv(index=False, header=False).encode()
    sheets = importers.trades("x.csv", book("q77", "Q77"))
    t = broker.read(sheets, broker.sense(sheets[0]), "Mine", "Third")
    assert (t.account, t.clients, t.broker, len(t.rows)) == ("Q77", ("Q77",), "Third", 2)
    sheets = importers.trades("x.csv", book("Q77", "Q78"))
    t = broker.read(sheets, broker.sense(sheets[0]))
    assert t.clients == ("Q77", "Q78") and t.account == ""


def test_a_template_keeps_its_broker(desk):
    desk.save_template("a|b", "Third trades", {"date": 0}, "Third")
    assert desk.templates() == {"a|b": ("Third trades", {"date": 0}, "Third")}
    desk.import_rows(1, [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))], "a", "Third trades", broker="Third", names={"ALPHA IND": "Alpha"})
    desk.save_template("a|b", "Third deals", {"date": 0}, "Third")          # its new name keeps what was learnt under the old
    assert desk.know("Third deals", [Row(1, DAY, "BUY", "ALPHA IND", D(1), D(10), D(10))], [])["ALPHA IND"][0] == "Alpha"
    assert desk.imports()[0]["kind"] == "Third deals"


def test_a_statement_of_two_columns_is_read_with_its_client():
    s = broker.open_sheet("h.csv", b"Client Code,Q77\n\nSymbol,Quantity\nALPHA,5\nBETA,2\n")
    assert broker.client(s[0]) == "Q77" and [(r.asset, r.qty) for r in broker.read_holdings(s)] == [("ALPHA", 5), ("BETA", 2)]


# ── a broker changes its file ────────────────────────────────────────────────────────────────────────────────────────
Z = ["Symbol", "ISIN", "Trade Date", "Exchange", "Segment", "Series", "Trade Type", "Auction", "Quantity", "Price", "Trade ID", "Order ID", "Order Execution Time"]
R = ["Transaction Date", "Scrip Name", "Series", "Exchange", "Book Type", "Settlement No", "Order No", "Trade No", "Transaction Type", "Qty", "Market Price", "Transaction Price", "Amount"]


def zerodha(head=Z, day="%Y-%m-%d", above=(["Client ID", "AB1234"], ["Tradebook for Equity from 2025-04-01"]), n=12):
    lines = [[["ALPHA", "BETA"][i % 2], ["INE000A01018", "INE000B01016"][i % 2], date(2025, 5, 5 + i % 5).strftime(day), "NSE", "EQ", "EQ", ["buy", "sell"][i % 3 == 2], False,
              10 + i, 100 + i / 4, 6_000_000 + i, 13_000 + i, f"2025-05-{5 + i % 5:02}T09:32:22"] for i in range(n)]
    return csv_of([*above, [], head, *lines])


def religare(head=R, drop=None, day="%d %b %Y"):
    lines = [[date(2025, 5, 5 + i % 5).strftime(day), ["ALPHA IND", "BETA LTD"][i % 2], "EQ", "NSE", "T1-NORMAL", 2025063 + i % 5, 11_000 + i, 212_000 + i, "BS"[i % 3 == 2], 10 + i, 100, 100.25 if i % 3 != 2 else 99.75,
              (10 + i) * (100.25 if i % 3 != 2 else 99.75)] for i in range(12)]
    rows = [head, *lines]
    if drop:
        at = head.index(drop)
        rows = [r[:at] + r[at + 1:] for r in rows]
    return csv_of([["Trade History Cash"], ["Client Id        :", "RX7099"], ["Client Name  :", "ASHA RAO"], [], *rows])


def csv_of(rows):
    return pd.DataFrame(rows).to_csv(index=False, header=False).encode()


def opened(data, file="book.csv", saved=None, codes=None):
    sheets = importers.trades(file, data)
    how = broker.recognise(sheets[0], file, saved, codes)
    return how, None if how.state == "unknown" else broker.read(sheets, None if how.state == "known" else how.columns, how.kind, how.broker)


def told(t):
    return [(r.date, r.kind, r.asset, r.qty, r.price, r.amount) for r in t.rows]


def test_a_changed_heading_is_read_the_same_and_said():
    was = told(opened(zerodha())[1])
    how, t = opened(zerodha([{"Quantity": "Traded Units", "Price": "Rate per share", "Trade Date": "Date of Trade"}.get(h, h) for h in Z]))
    assert (how.state, how.kind, how.broker, how.gone, how.came) == ("changed", "Zerodha tradebook", "Zerodha", [], []) and dict(how.renamed) == {
        "quantity": "traded units", "price": "rate per share", "trade date": "date of trade"} and told(t) == was
    assert not any(r.sure for r in t.rows) and t.account == "AB1234"
    for same in ([h.upper() for h in Z], [h.replace(" ", "") for h in Z], [h.lower().replace(" ", "_") for h in Z]):
        how, t = opened(zerodha(same))
        assert how.state == "known" and told(t) == was and all(r.sure for r in t.rows)
    was = told(opened(religare())[1])
    how, t = opened(religare([{"Transaction Price": "Rate incl. brokerage", "Amount": "Net Value", "Scrip Name": "Security"}.get(h, h) for h in R]))
    assert how.state == "changed" and told(t) == was and t.named == "Asha Rao"


def test_what_is_paid_stays_right_when_a_price_is_left_out():
    was = [(r.date, r.kind, r.qty, r.amount) for r in opened(religare())[1].rows]
    for gone in ("Transaction Price", "Market Price", "Amount"):
        how, t = opened(religare(drop=gone))
        assert how.state == "changed" and [(r.date, r.kind, r.qty, r.amount) for r in t.rows] == was, gone
    assert sum(r.brokerage for r in opened(religare(drop="Transaction Price"))[1].rows) == sum(r.brokerage for r in opened(religare())[1].rows) > 0


def test_what_cannot_be_told_is_asked_never_guessed():
    odd = [{"Quantity": "Vol", "Price": "Px"}.get(h, h) for h in Z]
    how, _ = opened(zerodha(odd))
    assert (how.state, how.kind) == ("unknown", "Zerodha tradebook") and "qty" not in how.columns         # and is said to look like it
    some = [{"Order ID": "Ref", "Segment": "Part", "Trade Date": "Deal date"}.get(h, h) for h in Z]
    assert opened(zerodha(some, above=()))[0].state == "unknown"            # nothing in it says whose it is
    assert opened(zerodha(some, above=(["AB1234"],)), codes={"AB1234": "Zerodha"})[0].state == "changed"
    turned = [{"Quantity": "Price", "Price": "Quantity"}.get(h, h) for h in Z]
    with pytest.raises(broker.Mixed):
        opened(zerodha(turned))


def test_your_own_template_outlives_a_change_of_order():
    head = ["Deal Day", "Paper", "Way", "Units", "Rate", "Ref"]
    lines = [["05/05/2025", "ALPHA", "Buy", 3, 100, 71], ["06/05/2025", "BETA", "Sell", 4, 50, 72], ["07/05/2025", "BETA", "Buy", 4, 50, 73]]
    saved = {"|".join(h.lower() for h in head): ("Third trades", {"date": 0, "symbol": 1, "side": 2, "qty": 3, "price": 4, "trade": 5}, "Third")}
    how, t = opened(csv_of([head, *lines]), saved=saved)
    assert how.state == "yours" and len(t.rows) == 3
    moved = csv_of([["Extra", *head[::-1]], *[["x", *x[::-1]] for x in lines]])
    how, again = opened(moved, saved=saved)
    assert how.state == "changed" and how.came == ["extra"] and told(again) == told(t)


def test_days_with_the_month_first_are_turned_round():
    was = told(opened(zerodha())[1])
    assert told(opened(zerodha(day="%d/%m/%Y"))[1]) == was == told(opened(zerodha(day="%d-%b-%y"))[1])
    late = lambda way: csv_of([Z, *[["ALPHA", "INE000A01018", d.strftime(way), "NSE", "EQ", "EQ", "buy", False, 1, 10, i, i, ""] for i, d in enumerate((date(2025, 5, 7), date(2025, 5, 20)))]])   # noqa: E731
    assert told(opened(late("%m/%d/%Y"))[1]) == told(opened(late("%d/%m/%Y"))[1])
    days = [date(2025, 9, d) for d in (1, 2, 3, 4, 5, 8)]                   # every one could be either; the other way round some are Saturdays and Sundays
    assert broker._month_first([d.strftime("%m/%d/%Y") for d in days]) and not broker._month_first([d.strftime("%d/%m/%Y") for d in days])
    with pytest.raises(EntryError):
        broker._day("2025063")


def test_a_page_under_a_workbooks_name_and_a_locked_or_old_workbook():
    grid = [["Client ID", "AB1234"], ["Symbol", "Trade Type", "Trade Date", "Quantity", "Price"], ["ALPHA", "buy", "05-05-2025", "10", "1,100.50"]]
    page = "<html><table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in grid) + "</table></html>"
    t = opened(page.encode(), "book.xls")[0]
    assert t.columns["price"] == 4
    old = b"\xd0\xcf\x11\xe0" + bytes(600)
    with pytest.raises(EntryError, match="old format"):
        broker.tables("a.xls", old)
    with pytest.raises(EntryError, match="password"):
        broker.tables("a.xlsx", old + "EncryptedPackage".encode("utf-16-le"))


def test_the_same_trades_in_a_changed_file_are_not_new(desk):
    def bring(data, pid=1, by="Zerodha", account="AB1234"):
        t = opened(data)[1]
        return desk.plan(pid, t.rows, by, account), t
    first = opened(zerodha())[1]
    desk.import_rows(1, first.rows, "a", first.kind, broker="Zerodha", account="AB1234")
    n = len(desk.txns(1))
    for head in (Z, [{"Trade ID": "Fill No", "Symbol": "Trading Symbol"}.get(h, h) for h in Z], [{"Trade ID": "Reference"}.get(h, h) for h in Z]):
        plan, t = bring(zerodha(head))
        assert not plan.fresh and not plan.differs, head
    isin_only = [{"Symbol": "Paper"}.get(h, h) for h in Z]
    assert opened(zerodha(isin_only))[0].state in ("changed", "unknown")
    assert bring(zerodha(n=18))[0].fresh and len(desk.txns(1)) == n         # later trades in the usual form are new
    other = [r for r in first.rows]                                         # another broker's trades on the same days for the same quantities are other trades
    for r in other:
        r.trade = r.trade.replace("|60", "|90")
    assert len(desk.plan(1, other, "Religare", "RX1").fresh) == n and len(desk.plan(1, other, "Zerodha", "ZZ9").fresh) == n


def test_a_brokers_name_with_its_companys_form_is_the_same_broker():
    from core.ledger import firm
    assert firm("Religare Broking Ltd.") == firm("RELIGARE") and firm("Zerodha Broking Limited") == "zerodha" and firm("Angel One") != firm("Angel Two") and firm("Broking Ltd")


def test_a_file_without_numbers_then_the_full_one_counts_nothing_twice(desk):
    whole = opened(zerodha())[1]
    at = Z.index("Trade ID")
    bare = opened(csv_of([r[:at] + r[at + 1:] if len(r) > at else r for r in ([None if c != c else c for c in x] for x in pd.read_csv(io.BytesIO(zerodha()), header=None, dtype=str, names=range(13), skip_blank_lines=False).values.tolist())]))[1]
    assert len(bare.rows) == len(whole.rows) and not any(r.trade for r in bare.rows)
    first = desk.import_rows(1, bare.rows, "a", bare.kind, broker="Zerodha", account="AB1234")
    for rows in (bare.rows, whole.rows):
        plan = desk.plan(1, rows, "Zerodha", "AB1234")
        assert not plan.fresh and not plan.differs
    later = opened(zerodha(n=18))[1]                                        # more trades on days that are here in part: asked, not added
    plan = desk.plan(1, later.rows, "Zerodha", "AB1234")
    assert plan.differs and not {(r.date, r.kind, r.asset) for r, _ in plan.fresh} & {(t.date, t.kind, desk.assets()[t.asset]["name"]) for t in desk.txns(1)}
    desk.undo_import(first)
    assert not desk.txns(1) and len(desk.plan(1, whole.rows, "Zerodha", "AB1234").fresh)


def test_a_share_renamed_or_a_number_rewritten_is_the_same_trade(desk):
    def fill(trade, qty=5, place="NSE", name="Alpha"):
        return Row(1, DAY, "BUY", name, D(qty), D(10), D(qty * 10), exchange=place, trade=trade, fill=True)
    desk.import_rows(1, [fill("NSE|1"), fill("NSE|2", 7)], "a", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    plan = lambda *rows: desk.plan(1, list(rows), "Zerodha", "AB1234")      # noqa: E731
    got = plan(fill("NSE|0001"), fill("NSE|0002", 7))
    assert not got.fresh and got.alike
    assert plan(fill("NSE|0001")).differs                                   # a part of it, by other numbers: left to the reader
    assert plan(fill("NSE|1"), fill("NSE|3")).fresh                         # the day goes on: what is not here yet is new
    assert plan(fill("BSE|1", place="BSE")).fresh                           # as is another exchange's


def test_a_code_learnt_from_files_goes_with_the_last_of_them(desk):
    def bring(day, account="AB1234", by="Zerodha"):
        r = Row(1, date(2025, 5, day), "BUY", "Alpha", D(1), D(10), D(10), exchange="NSE", trade=f"{by}|{day}", fill=True)
        return desk.import_rows(1, [r], "a", "x", broker=by, account=account)
    bring(2, "RX1", "Religare")                                             # the portfolio has another broker's trades
    one, two = bring(5), bring(6)
    desk.undo_import(one)
    assert desk.account("Zerodha", "AB1234") == 1                           # the second file is still here
    desk.undo_import(two)
    assert desk.account("Zerodha", "AB1234") is None and desk.account("Religare", "RX1") == 1
    desk.add_client(1, "Zerodha", "AB1234")                                 # what was entered by hand stays
    desk.undo_import(bring(7))
    assert desk.account("Zerodha", "AB1234") == 1


def test_a_share_under_another_name_is_known_by_its_trades(desk):
    """The record's history calls a share one thing and the broker another, and no list has the old name."""
    def row(day, name, qty, price, kind="BUY", symbol="", trade=""):
        return Row(1, date(2025, 5, day), kind, name, D(qty), D(price), D(qty) * D(price), symbol=symbol, trade=trade)
    desk.import_rows(1, [row(5, "Old Name Finance", 99, 249), row(7, "Old Name Finance", 99, 300, "SELL"), row(5, "Beta", 7, 50), row(6, "Beta", 7, 51)], "h", "MProfit transactions")
    file = [row(5, "New Name Finance", 99, 249, symbol="NEWFIN"), row(7, "New Name Finance", 99, 300, "SELL", "NEWFIN"), row(9, "New Name Finance", 5, 310, symbol="NEWFIN"),
            row(5, "Gamma", 7, 50, symbol="GAMMA"), row(5, "Beta", 7, 50, symbol="BETA")]
    got = desk.told_by_trades(file, [1, 2])
    assert {k: (a["name"], n, sure) for k, (a, n, sure) in got.items()} == {"New Name Finance": ("Old Name Finance", 2, True)}       # Beta is named by the file itself
    assert desk.told_by_trades(file, [2]) == {}
    alone = desk.told_by_trades([row(5, "One", 99, "249.5", symbol="ONE")], [1])
    assert [v[1:] for v in alone.values()] == [(1, False)]                                # one day, not to the rupee: asked, not ticked
    assert desk.told_by_trades([row(5, "One", 98, 249, symbol="ONE")], [1]) == {}
    assert desk.told_by_trades([row(5, "One", 99, 249), row(7, "One", 98, 300, "SELL"), row(6, "One", 1, 300)], [1]) == {}     # most of its days are not here
    aid = next(k for k, a in desk.assets().items() if a["name"] == "Old Name Finance")
    desk.set_symbols({aid: ("OTHER", "")})
    assert desk.told_by_trades(file, [1]) == {}                                         # two symbols, two shares
    desk.set_symbols({aid: ("", "")})
    desk.learn(1, "Zerodha tradebook", {"NEWFIN": ("Old Name Finance", "NEWFIN", "")})
    assert desk.assets()[aid]["symbol"] == "NEWFIN"
    assert desk.know("Zerodha tradebook", [row(5, "NEWFIN", 1, 1)], pd.DataFrame(columns=["SYMBOL", "NAME", "ISIN", "INDEX"]))["NEWFIN"][0] == "Old Name Finance"


def test_trades_already_counted_under_two_names_are_said(desk):
    def rows(name, symbol=""):
        return [Row(1, date(2025, 5, d), "BUY", name, D(9), D(100 + d), D(9) * (100 + d), symbol=symbol) for d in (5, 6, 7)]
    desk.import_rows(1, rows("Old Name"), "h", "MProfit transactions")
    assert desk.doubled([1, 2]) == []
    late = desk.import_rows(1, rows("New Name", "NEW"), "b", "Zerodha tradebook")
    assert [(p, a["name"], b["name"], n) for p, a, b, n in desk.doubled([1, 2])] == [(1, "New Name", "Old Name", 3)]
    desk.undo_import(late)
    assert desk.doubled([1, 2]) == [] and [v[0]["name"] for v in desk.told_by_trades(rows("New Name", "NEW"), [1]).values()] == ["Old Name"]


def test_a_list_of_orders_is_asked_about_and_only_those_done_are_read():
    head = ["Order Date", "Scrip Name", "Exchange", "Order No", "Transaction Type", "Qty", "Market Price", "Order Status"]
    data = csv_of([["Client Id :", "RX7099"], ["Religare"], head, *[["05 May 2025", "ALPHA", "NSE", i, "B", 5, 10.5, s] for i, s in enumerate(["Executed", "Rejected", "Cancelled"])]])
    how, _ = opened(data, codes={"RX7099": "Religare"})
    assert how.state == "unknown" and how.broker == "Religare"
    t = broker.read(importers.trades("a.csv", data), how.columns, "Orders", "Religare")
    assert len(t.rows) == 1 and len(t.aside) == 2


def test_the_lines_say_whose_they_are_before_a_label_does():
    line = ["ALPHA", "INE000A01018", "05/20/25", "NSE", "EQ", "EQ", "buy", False, 1, 10, 1, 1, "", "AB1234"]
    t = opened(csv_of([["Login ID:", "DLR77"], [*Z, "Client Code"], line, [*line[:2], "05/06/25", *line[3:]]]))[1]
    assert t.account == "AB1234" and [r.date for r in t.rows] == [date(2025, 5, 6), date(2025, 5, 20)]          # and the month first, with a short year


def test_a_registered_code_elsewhere_in_the_file_does_not_overrule_its_label(desk):
    from views.importing import client_of
    desk.set_clients(1, [("Religare", "RX100"), ("Religare", "2025")])
    assert client_of(desk, "a.csv", "rx200", frozenset({"RX200", "RX100"}), by="Religare") == "RX200"
    assert client_of(desk, "a.csv", "", frozenset({"RX100", "2025"}), by="Religare") == "RX100"
    assert client_of(desk, "a.csv", "", frozenset({"2025"}), by="Religare") == ""


def test_a_share_renamed_within_a_file_is_one(desk):
    listed = pd.DataFrame({"SYMBOL": ["BETA"], "NAME": ["Beta Limited"], "ISIN": ["INE000B01016"], "INDEX": [""]})
    rows = [Row(1, DAY, "BUY", "ALPHAC", D(1), D(10), D(10), symbol="ALPHAC", isin="INE000A01018"),
            Row(2, date(2025, 6, 5), "SELL", "ALPHA", D(1), D(10), D(10), symbol="ALPHA", isin="INE000A01018")]
    got = desk.know("x", rows, listed)
    assert got["ALPHAC"] == got["ALPHA"] and got["ALPHA"][1:] == ("ALPHA", "INE000A01018")


def test_two_brokers_like_trades_without_numbers_are_two(desk):
    def rows():
        return [Row(1, DAY, "BUY", "Alpha", D(5), D(10), D(50), fill=True)]
    desk.import_rows(1, rows(), "a", "x", broker="Zerodha", account="AB1234")
    assert not desk.plan(1, rows(), "Zerodha", "AB1234").fresh
    plan = desk.plan(1, rows(), "Religare", "RX7099")
    assert len(plan.fresh) == 1 and not plan.already
    desk.import_rows(1, rows(), "b", "y", broker="Religare", account="RX7099")
    assert sum(t.qty for t in desk.txns(1)) == 10


@pytest.mark.parametrize("head, cells, held", [
    (["Company Name", "ISIN", "Net Quantity"], [[10], [5]], [10, 5]),
    (["Stock", "ISIN", "Units"], [[10], [5]], [10, 5]),
    (["Scrip Name", "ISIN", "Free Qty", "Pledged Qty", "Total Qty"], [[6, 4, 10], [5, 0, 5]], [10, 5]),
    (["Scrip Name", "ISIN", "Free Qty", "Margin Pledged Qty", "Avg Cost"], [[6, 4, 99], [5, 0, 99]], [10, 5]),
    (["Scrip Name", "ISIN", "Buy Qty", "Sell Qty", "Net Qty", "Avg. Buy Price"], [[12, 2, 10, 99], [5, 0, 5, 99]], [10, 5]),
    (["Name", "ISIN", "NSDL Qty", "CDSL Qty"], [[6, 4], [5, 0]], []),
])
def test_a_holding_statement_in_a_brokers_own_words(head, cells, held):
    lines = [[n, i, *c] for n, i, c in zip(("ALPHA", "BETA"), ("INE000A01018", "INE000B01016"), cells)]
    s = broker.open_holdings("h.csv", csv_of([["Client ID", "AB1234"], [], head, *lines]))
    assert [r.qty for r in broker.read_holdings(s)] == held


def test_a_trade_book_is_not_a_holding_statement():
    with pytest.raises(EntryError, match="list of trades"):
        broker.open_holdings("t.csv", zerodha())
