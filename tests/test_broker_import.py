"""Brokers' files, joining, overlap between files, reconciling and the reports. Every name and figure here is invented."""

import io
import sys
import zipfile
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import importers, listing, market, schema, statements  # noqa: E402
from core.importers import broker  # noqa: E402
from core.ledger import Desk, EntryError, Row, create_owner  # noqa: E402
from core.schema import migrate  # noqa: E402
from core.store import Record  # noqa: E402
from test_store_access import Memory  # noqa: E402
from views.reconcile import compare  # noqa: E402
from views.reports import as_csv  # noqa: E402

LISTED = pd.DataFrame([("ALPHA", "Alpha Industries Limited", "INE000A01001", ""), ("ALPHB", "Alpine Hotels Limited", "INE000B01001", ""),
                       ("BETA", "Beta Power Limited", "INE000C01001", "")], columns=["SYMBOL", "NAME", "ISIN", "INDEX"])
ZERODHA = ["Symbol", "ISIN", "Trade Date", "Exchange", "Segment", "Series", "Trade Type", "Auction", "Quantity", "Price", "Trade ID", "Order ID",
           "Order Execution Time"]


def tradebook(*fills):
    """(symbol, isin, day, side, quantity, price, number, segment)"""
    head = [["Client ID", "AB1234"], ["Tradebook for Equity"], []]
    lines = [[s, i, d, "NSE", seg, "EQ", side, "false", q, p, n, "9", f"{d}T10:00:00"] for s, i, d, side, q, p, n, seg in fills]
    out = io.BytesIO()
    pd.DataFrame(head + [ZERODHA] + lines).to_excel(out, header=False, index=False)
    return out.getvalue()


A, B = ("ALPHA", "INE000A01001"), ("BETA", "")
MORNING = [(*A, "2025-05-05", "buy", 10, 100, "1", "EQ"), (*A, "2025-05-05", "buy", 30, 104, "2", "EQ")]
EVENING = [(*A, "2025-05-05", "buy", 5, 110, "3", "EQ"), (*B, "2025-05-06", "sell", 4, 50, "4", "EQ")]


def trades(data, **kw):
    return broker.read(importers.trades("tradebook.xlsx", data), **kw)


def named(desk, t):
    known = desk.know(t.kind, t.rows, LISTED)
    assert set(known) == {r.asset for r in t.rows}
    for r in t.rows:
        r.asset, r.symbol, r.isin = known[r.asset]
    return t.rows, {k: v[0] for k, v in known.items()}


@pytest.fixture
def desk():
    rec = Record(Memory(), migrate)
    rec.open()
    return Desk(rec, create_owner(rec, "owner@example.com", "a long password"))


@pytest.fixture
def pid(desk):
    return desk.save_portfolio(desk.add_family("One"), "P1")


def kept(desk, pid):
    return [(r["date"], r["kind"], r["asset"], D(r["qty"]), D(r["price"])) for r in reversed(desk.register(("portfolio", pid)))]


def test_a_days_trades_join_and_a_longer_file_adds_only_the_rest(desk, pid):
    rows, names = named(desk, trades(tradebook(*MORNING)))
    desk.import_rows(pid, rows, "a.xlsx", "Zerodha tradebook", names=names, broker="Zerodha", account="AB1234")
    assert kept(desk, pid) == [("2025-05-05", "BUY", "Alpha Industries", D(40), D(103))]
    assert desk.account("Zerodha", "ab1234") == pid and desk.account("", "AB1234") == pid and desk.account("Other", "AB1234") is None
    whole, _ = named(desk, trades(tradebook(*MORNING, *EVENING)))
    plan = desk.plan(pid, whole)
    assert plan.already == 2 and [(r.asset, r.qty) for r, _ in plan.fresh] == [("Alpha Industries", 5), ("Beta Power", 4)] and not plan.differs
    desk.import_rows(pid, whole, "b.xlsx", "Zerodha tradebook")
    with pytest.raises(EntryError):
        desk.import_rows(pid, whole, "b.xlsx", "Zerodha tradebook")
    assert desk.book(pid).held(next(a for a, x in desk.assets().items() if x["symbol"] == "ALPHA"))[0] == 45


def test_undoing_a_trade_file_lets_it_in_again(desk, pid):
    rows, _ = named(desk, trades(tradebook(*MORNING)))
    desk.undo_import(desk.import_rows(pid, rows, "a.xlsx", "Zerodha tradebook"))
    assert not kept(desk, pid) and len(desk.plan(pid, rows).fresh) == 1


def test_the_same_number_twice_in_one_file_is_two_trades(desk, pid):
    rows, _ = named(desk, trades(tradebook((*A, "2025-05-05", "buy", 10, 100, "1", "EQ"), (*A, "2025-05-05", "buy", 10, 100, "1", "EQ"))))
    desk.import_rows(pid, rows, "a.xlsx", "Zerodha tradebook")
    assert kept(desk, pid)[0][3] == 20


def test_futures_and_words_that_are_no_trade_are_left_aside():
    t = trades(tradebook(*MORNING, ("ALPHAFUT", "", "2025-05-05", "buy", 1, 1, "8", "FO"), (*A, "2025-05-05", "pledge", 1, 1, "9", "EQ")))
    assert len(t.rows) == 2 and len(t.aside) == 2 and t.account == "AB1234" and t.broker == "Zerodha"


@pytest.mark.parametrize("qty, alike, differs", [(40, 1, 0), (35, 0, 1)])
def test_trades_already_here_from_another_file_are_not_added_again(desk, pid, qty, alike, differs):
    other = Row(1, date(2025, 5, 5), "BUY", "Alpha Industries", D(qty), D(103), D(103 * qty))
    rows, _ = named(desk, trades(tradebook(*MORNING)))
    for first, then in (([other], rows), (rows, [other])):
        n = desk.import_rows(pid, first, "one", "x")
        plan = desk.plan(pid, then)
        assert (len(plan.fresh), len(plan.alike), len(plan.differs)) == (0, alike, differs)
        desk.undo_import(n)


def test_two_files_without_trade_numbers_are_compared_as_well(desk, pid):
    one = Row(1, date(2025, 5, 5), "BUY", "Alpha", D(10), D(100), D(1000))
    desk.import_rows(pid, [one], "a", "MProfit")
    plan = desk.plan(pid, [Row(1, date(2025, 5, 5), "BUY", "Alpha", D(10), D(100), D("1003.5"))])
    assert len(plan.alike) == 1 and not plan.fresh


def test_a_file_that_uses_a_shares_earlier_name_adds_nothing_twice(desk, pid):
    one, two = (Row(n, date(2025, 5, n), "BUY", "Alpha Old", D(10), D(100), D(1000)) for n in (1, 2))
    desk.import_rows(pid, [one], "a", "MProfit")
    desk.rename_asset(next(iter(desk.assets())), "Alpha New")
    plan = desk.plan(pid, [one, two])
    assert plan.already == 1 and not plan.new_assets
    desk.import_rows(pid, [one, two], "b", "MProfit")
    assert [a["name"] for a in desk.assets().values()] == ["Alpha New"] and len(kept(desk, pid)) == 2


HISTORY = ["Sr", "Transaction Date", "Scrip Name", "Exchange", "Book Type", "Settlement No", "Order No", "Trade No", "Transaction Type", "Qty",
           "Market Price", "Transaction Price", "Amount"]


def history(*lines):
    return pd.DataFrame([["Client ID", "Z9"], HISTORY, *lines]).to_csv(index=False, header=False).encode()


def test_lines_whose_cells_moved_are_mended_only_when_they_agree():
    good = [[n, "05/05/2025", "ALPHA IND", "NSE", "N", "S1", "O1", n, -q, -q * p, "", "", ""] for n, q, p in ((1, 10, 99.5), (2, 5, 99.6))]
    lone = [[3, "06/05/2025", "BETA POW", "NSE", "N", "S1", "O2", 3, 7, 700, "", "", ""]]
    plain = [[4, "07/05/2025", "ALPHA IND", "NSE", "N", "S1", "O3", 4, "Buy", 2, 100, 100.5, 201]]
    t = broker.read(importers.trades("h.csv", history(*good, *lone, *plain)))
    assert t.kind == "Religare trade book" and t.broker == "Religare" and t.mended == 2 and len(t.aside) == 1
    assert [(r.kind, r.qty) for r in t.rows] == [("SELL", 10), ("SELL", 5), ("BUY", 2)]
    assert t.rows[2].brokerage == 1 and t.rows[2].amount == 201


def test_an_unknown_file_is_read_once_its_columns_are_matched(desk):
    data = b"My broker\nDeal Date,Security,Deal,Qty,Rate\n03/03/2025,Alpha,Purchase,10,100\n04/03/2025,Alpha,Sale,4,110\n"
    sheet, = importers.trades("x.csv", data)
    cols = broker.sense(sheet)
    assert not sheet.kind and cols["side"] == 2         # by what stands in the column, not by its heading
    desk.save_template(sheet.sign, "Mine", cols)
    kind, columns, _ = desk.templates()[sheet.sign]
    t = broker.read([sheet], columns, kind)
    assert t.kind == "Mine" and [(r.kind, r.qty, r.amount) for r in t.rows] == [("BUY", 10, 1000), ("SELL", 4, 440)]


def day_file(*lines):
    return pd.DataFrame(lines, columns=["SYMBOL", "ISIN", "HIGH", "LOW", "CLOSE", "PREV", "NAME"])


def test_a_shortened_name_is_known_by_the_prices_paid():
    d, e = date(2025, 5, 5), date(2025, 5, 6)
    days = {d: day_file(("ALPHA", "INE000A01001", 105, 99, 100, 98, ""), ("ALPHB", "INE000B01001", 104, 98, 100, 98, "")),
            e: day_file(("ALPHA", "INE000A01001", 120, 110, 115, 100, ""), ("ALPHB", "INE000B01001", 90, 80, 85, 100, ""))}
    asked = {"ALP": [(d, D(100), D(101)), (e, D(111), D(119))], "ZETA": [(d, D(100), D(101))]}
    assert listing.by_price(asked, days, LISTED) == {"ALP": ["ALPHA"], "ZETA": []}


class Site:
    def __init__(self, files):
        self.files = files

    def get(self, url, **_):
        body = next((v for k, v in self.files.items() if k in url), None)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("f.csv", body or "")

        class R:
            status_code, content = (200, out.getvalue()) if body else (404, b"")
            raise_for_status = staticmethod(lambda: None)
        return R


def test_the_exchanges_day_file_is_read_in_both_shapes_and_a_holiday_steps_back():
    new = "TradDt,TckrSymb,ISIN,SctySrs,FinInstrmNm,HghPric,LwPric,ClsPric,PrvsClsgPric\n2025-05-02,ALPHA,INE000A01001,EQ,Alpha,11,9,10,8\n"
    old = "SYMBOL,SERIES,HIGH,LOW,CLOSE,PREVCLOSE,TIMESTAMP,ISIN\nALPHA,EQ,11,9,10,8,02-MAY-2023,INE000A01001\n"
    site = Site({"20250502": new, "cm02MAY2023": old})
    on, f = market.last_session(date(2025, 5, 4), site)
    assert on == date(2025, 5, 2) and f["CLOSE"][0] == 10
    assert market.day(date(2023, 5, 2), site)["PREV"][0] == 8


def test_a_record_saved_by_the_first_release_opens(tmp_path):
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.executescript(schema._STEPS[0])
    con.execute("PRAGMA user_version=1")
    migrate(con)
    assert con.execute("PRAGMA user_version").fetchone()[0] == len(schema._STEPS)
    assert "levies" in {r[1] for r in con.execute("PRAGMA table_info(txn)")}


# ── charges, reconciling, reports ────────────────────────────────────────────────────────────────────────────────────
def note(desk, pid, **kw):
    desk.add_note(pid, date(2025, 5, 5), [{"side": "BUY", "asset": "Alpha", "qty": 10, "price": 100, "brokerage": 5}], broker="B", contract="C1",
                  settlement="S1", stt=1, stamp="0.5", gst="0.9", turnover="0.6", **kw)
    return D(desk.register(("portfolio", pid))[0]["amount"])


def test_charges_are_kept_and_can_be_moved_in_and_out_of_cost(desk, pid):
    assert note(desk, pid, spread=False) == 1005
    amount = lambda: D(desk.register(("portfolio", pid))[0]["amount"])                                                # noqa: E731
    year = date(2025, 4, 1), date(2026, 3, 31)
    ids = [r["id"] for r in desk.register(("portfolio", pid))]
    assert desk.spread_charges(ids, True) == 1 and amount() == 1007        # STT is no cost by tax law
    before = len(desk.audit())
    assert desk.spread_charges(ids, True) == 0 and len(desk.audit()) == before
    desk.spread_charges(ids, False)
    assert amount() == 1005
    r = statements.notes(desk, ("portfolio", pid), *year, True)
    assert r.rows[-1][4:] == [5, 1, D("0.5"), D("0.9"), D("0.6"), 0, 8]


def test_reconcile_names_every_difference(desk, pid):
    for name, qty in (("Alpha Industries", 10), ("Beta Power", 5), ("Gamma", 1)):
        desk.add(pid, "OPENING", name, date(2025, 5, 5), qty=qty, amount=100)
    statement = b"Holdings\nSymbol,ISIN,Quantity Available,Quantity Pledged (Margin)\nALPHA,INE000A01001,6,4\nBETA,,4,0\nALPHB,,3,0\n"
    got = {r[0]: r[5] for r in compare(desk, pid, date(2025, 6, 1), broker.read_holdings(broker.open_sheet("h.csv", statement)), LISTED)}
    assert got == {"Alpha Industries": "Agrees", "Beta Power": "Not matching", "Alpine Hotels": "Missing in Samhita", "Gamma": "Missing in file"}


def test_every_report_adds_up(desk, pid):
    at = ("portfolio", pid)
    desk.add(pid, "OPENING", "Alpha", date(2024, 1, 1), qty=10, amount=1000)
    desk.add_note(pid, date(2025, 5, 5), [{"side": "SELL", "asset": "Alpha", "qty": 4, "price": 150, "brokerage": 0}])
    desk.add_note(pid, date(2025, 5, 6), [{"side": "SELL", "asset": "Beta", "qty": 2, "price": 10, "brokerage": 0}])
    since, until = date(2025, 4, 1), date(2026, 3, 31)
    held = desk.holdings(at, {"name:Alpha": (200.0, 190.0)}, until)
    made = {k: statements.build(k, desk, at, since, until, held) for k in statements.KINDS_OF.keys() - statements.EARNED}
    for r in made.values():
        assert {len(x) for x in r.rows} <= {len(r.head)} == {len(r.places)} and as_csv(r)
    assert made["Portfolio summary"].rows[-1][-1] == 1200
    assert made["Transaction-wise returns"].rows[-1][9] == 800 and [r[1] for r in made["Transaction-wise returns"].rows[:-1]] == ["Closed", "Open"]
    assert [r[2:] for r in made["Stock register"].rows] == [[10, 0, 4, 6]]       # a sale of what never came is not a movement
    assert [(r[0], r[4]) for r in made["Closing balance"].rows] == [("Alpha", 6)]


def test_a_csv_cell_that_looks_like_a_formula_stays_text():
    r = statements.Report("x", ["Asset name", "Quantity"], [["=1+1", D(-5)]], [0, 0], total=False)
    assert b"'=1+1,-5" in as_csv(r)


# ── files of other shapes ────────────────────────────────────────────────────────────────────────────────────────────
def book_of(**sheets):
    out = io.BytesIO()
    with pd.ExcelWriter(out) as w:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(w, sheet_name=name, header=False, index=False)
    return out.getvalue()


@pytest.mark.parametrize("data", [
    b"Date;Symbol;Type;Qty;Price\n03/03/2025;ALPHA;Buy;10;100\n", b"Date\tSymbol\tType\tQty\tPrice\n03-Mar-2025 10:15:01\tALPHA\tB\t10\t100\n",
    b"When,Particulars,P or S,Nos,At\n20250303,ALPHA,P,10,100\n"])
def test_other_files_open_whatever_parts_or_heads_their_columns(data):
    sheet, = importers.trades("x.csv", data)
    cols = broker.sense(sheet)
    if "qty" not in cols:
        cols |= {"name": 1, "qty": 3, "price": 4}       # as the reader would say
    r, = broker.read([sheet], cols).rows
    assert (r.date, r.kind, r.asset, r.qty, r.price) == (date(2025, 3, 3), "BUY", "ALPHA", 10, 100)


def test_a_minus_is_a_sale_when_no_column_says():
    t = broker.read(importers.trades("x.csv", b"Date,Symbol,Qty,Price\n03/03/2025,ALPHA,10,100\n04/03/2025,ALPHA,-4,100\n"))
    assert [(r.kind, r.qty) for r in t.rows] == [("BUY", 10), ("SELL", 4)]


def test_bonds_and_sheets_that_differ_are_named_not_dropped():
    head = ["Symbol", "ISIN", "Trade Date", "Trade Type", "Quantity", "Price"]
    t = broker.read(importers.trades("x.xlsx", book_of(
        a=[head, ["GOLD-GB", "IN0020000000", "2025-03-03", "buy", 1, 100], ["ALPHA", "INE000A01001", "2025-03-03", "buy", 1, 100]],
        b=[[*head, "Extra"], ["BETA", "", "2025-03-03", "buy", 1, 100, 1]])))
    assert [r.asset for r in t.rows] == ["ALPHA"] and len(t.aside) == 2


@pytest.mark.parametrize("above, code", [(["Client ID", "AB1234"], "AB1234"), (["Client Code : Z99", ""], "Z99"), (["Client Name", "Somebody 1"], "")])
def test_the_clients_code_is_read_beside_or_after_its_label(above, code):
    data = pd.DataFrame([above, ["Date", "Symbol", "Type", "Qty", "Price"], ["03/03/2025", "ALPHA", "Buy", 1, 100]]).to_csv(index=False, header=False).encode()
    assert broker.read(importers.trades("x.csv", data)).account == code


HELD = [["Client ID", "A1"], ["Symbol", "ISIN", "Quantity Available", "Quantity Pledged (Margin)", "Average Price"], ["ALPHA", "INE000A01001", 10, 2, 100]]


def test_a_statement_that_repeats_its_shares_in_a_second_sheet_counts_them_once():
    row, = broker.read_holdings(broker.open_sheet("h.xlsx", book_of(Equity=HELD, Combined=HELD)))
    assert row.qty == 12


def test_a_brokers_holdings_can_begin_a_record(desk):
    data = book_of(Equity=HELD)
    assert not importers.trades("h.xlsx", data)
    kind, rows, _ = importers.read("h.xlsx", data, date(2025, 4, 1))
    rows = desk.settle(rows, LISTED)
    assert kind == "Opening balances" and [(r.asset, r.qty, r.amount) for r in rows] == [("Alpha Industries", 12, 1200)]


# ── one share, one name ──────────────────────────────────────────────────────────────────────────────────────────────
def test_mprofits_names_after_a_brokers_file_make_no_second_share(desk, pid):
    rows, _ = named(desk, trades(tradebook(*MORNING)))
    desk.import_rows(pid, rows, "a.xlsx", "Zerodha tradebook")
    given = [Row(1, date(2025, 5, 5), "BUY", "Alpha Industries Ltd", D(40), D(103), D(4120)), Row(2, date(2025, 5, 7), "BUY", "Alpha Industries Ltd", D(1), D(9), D(9))]
    rows = desk.settle(given, LISTED)
    plan = desk.plan(pid, rows)
    assert len(plan.alike) == 1 and len(plan.fresh) == 1 and not plan.new_assets
    desk.import_rows(pid, rows, "m.csv", "MProfit")
    assert desk.plan(pid, desk.settle(given, LISTED)).already == 1
    assert len(desk.assets()) == 1


def test_two_names_of_one_file_are_never_made_one(desk, pid):
    desk.add(pid, "OPENING", "Alpha Industries", date(2025, 5, 5), qty=1, amount=1)
    rows = [Row(n, date(2025, 5, 6), "BUY", a, D(1), D(1), D(1)) for n, a in enumerate(("Alpha Industries", "Alpha Industries (New)"))]
    assert [r.asset for r in desk.settle(rows, LISTED)] == ["Alpha Industries", "Alpha Industries (New)"]


def test_a_share_written_twice_can_be_joined(desk, pid):
    one = [Row(1, date(2025, 5, 1), "BUY", "Alfa", D(10), D(100), D(1000))]
    desk.import_rows(pid, one, "a", "MProfit")
    desk.add(pid, "OPENING", "Alpha Industries", date(2025, 4, 1), qty=5, amount=50)
    ids = {a["name"]: k for k, a in desk.assets().items()}
    desk.set_symbols({k: ("ALPHA", "INE000A01001") for k in ids.values()})
    (keep, drop), = desk.twins()
    desk.join_assets(ids["Alfa"], ids["Alpha Industries"])
    assert desk.book(pid).held(ids["Alpha Industries"])[0] == 15 and not desk.twins()
    assert desk.plan(pid, one).already == 1             # its own file still knows it


def test_two_shares_with_symbols_of_their_own_are_not_joined(desk, pid):
    for name, symbol in (("Alpha", "ALPHA"), ("Beta", "BETA")):
        desk.add(pid, "OPENING", name, date(2025, 4, 1), qty=5, amount=50)
        desk.set_symbols({a: (symbol, "") for a, x in desk.assets().items() if x["name"] == name})
    with pytest.raises(EntryError):
        desk.join_assets(*desk.assets())


def test_a_demerged_share_is_not_joined_to_its_parent(desk, pid):
    desk.add(pid, "OPENING", "Alpha", date(2025, 4, 1), qty=5, amount=50)
    desk.add(pid, "DEMERGER", "Alpha", date(2025, 5, 1), other="Alpha New", other_qty=5, kept=90)
    a, b = desk.assets()
    with pytest.raises(EntryError):
        desk.join_assets(a, b)


def test_joining_needs_the_right_over_every_portfolio_that_holds_it(desk, pid):
    from core.access import AccessError, Guard
    from core.ledger import join
    other = desk.save_portfolio(desk.add_family("Two"), "P2")
    for p in (pid, other):
        desk.add(p, "OPENING", "Alpha", date(2025, 4, 1), qty=5, amount=50)
    desk.add(pid, "OPENING", "Alfa", date(2025, 4, 1), qty=5, amount=50)
    code = desk.add_user("user@example.com", "user", [{"portfolio_id": pid, "can_read": 1, "can_write": 1}])
    user = Desk(desk.record, join(desk.record, Guard(), "user@example.com", code, "another password"))
    ids = {a["name"]: k for k, a in desk.assets().items()}
    with pytest.raises(AccessError):
        user.join_assets(ids["Alpha"], ids["Alfa"])
    user.join_assets(ids["Alfa"], ids["Alpha"])


def test_an_import_undone_forgets_where_the_client_went(desk, pid):
    rows, names = named(desk, trades(tradebook(*MORNING)))
    n = desk.import_rows(pid, rows, "a.xlsx", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    desk.undo_import(n)
    assert desk.account("Zerodha", "AB1234") is None and not desk.clients()


def test_the_day_is_indias(monkeypatch):
    import core.ledger as ledger
    from datetime import datetime, timezone

    class Late(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2025, 5, 5, 20, 0, tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr(ledger, "datetime", Late)
    assert ledger.today() == date(2025, 5, 6)


def test_a_name_and_a_symbol_of_one_share_are_found_as_twins(desk, pid):
    desk.add(pid, "OPENING", "Alpha Industries Ltd", date(2025, 4, 1), qty=5, amount=50)
    desk.add(pid, "OPENING", "ALPHA Ind", date(2025, 4, 1), qty=5, amount=50)
    desk.set_symbols({next(k for k, a in desk.assets().items() if a["name"] == "ALPHA Ind"): ("ALPHA", "INE000A01001")})
    assert not desk.twins() and len(desk.twins(LISTED)) == 1


def test_mprofits_names_are_kept_even_when_they_are_symbols(desk):
    rows = [Row(1, date(2025, 5, 5), "BUY", "ALPHA", D(1), D(1), D(1), symbol="ALPHA", isin="INE000A01001")]
    assert desk.settle(rows, LISTED, False)[0].asset == "ALPHA" and desk.settle(rows, LISTED)[0].asset == "Alpha Industries"


def test_names_that_mean_nothing_are_told_by_the_prices_paid(monkeypatch):
    from core import market
    from views import importing
    day = date(2025, 5, 5)
    frame = pd.DataFrame([["ALPHA", "Alpha Industries Limited", "INE000A01001", 105.0, 95.0, 100.0, 99.0], ["BETA", "Beta Works Limited", "INE000B01001", 105.0, 95.0, 100.0, 99.0]],
                         columns=["SYMBOL", "NAME", "ISIN", "HIGH", "LOW", "CLOSE", "PREV"])
    monkeypatch.setattr(market, "days", lambda wanted: {d: frame for d in wanted})
    monkeypatch.setattr(importing, "listed", lambda: LISTED)
    importing._by_price.clear()
    rows = [Row(n, day, "BUY", name, D(1), D(price), D(price)) for n, (name, price) in enumerate([("Alpha Indl", 100), ("Alpha Inds Rs", 500), ("Zzz", 100)])]
    assert importing._told_by_price(rows) == {"Alpha Indl": ("ALPHA", "INE000A01001")}


def test_a_file_is_known_by_the_trades_a_portfolio_has_already(desk):
    fam = desk.add_family("Kin")
    one, two = desk.save_portfolio(fam, "One"), desk.save_portfolio(fam, "Two")
    lines = [[n, f"0{n}/05/2025", "ALPHA IND", "NSE", "N", "S1", "O1", n, "Buy", 4, 100, 100.25, 401] for n in (5, 6, 7)]
    split = [[8, "07/05/2025", "ALPHA IND", "NSE", "N", "S1", "O2", 8, "Buy", 1, 100, 100.25, 100.25]]
    rows = broker.read(importers.trades("h.csv", history(*lines, *split))).rows
    for day, qty in ((5, 4), (6, 4), (7, 5)):              # as another file or a hand had put them: one line a day
        desk.add(one, "BUY", "Alpha Ind", date(2025, 5, day), qty=qty, amount=qty * D("100.25"))
    desk.add(two, "BUY", "Alpha Ind", date(2025, 5, 5), qty=4, amount=900)              # the same day and number, not the same trade
    assert desk.where(rows) == (3, {one: 3})
    plan = desk.plan(one, rows)
    assert not plan.fresh and not plan.differs and len(plan.alike) == 3
    desk.import_rows(two, rows, "h.csv", "Religare trade book", broker="Religare", also_alike=True)
    again = desk.plan(two, rows)
    assert again.already == 4 and not again.fresh and not again.alike


def test_a_ledger_of_money_is_not_a_list_of_trades():
    assert broker.is_money(["date", "voucher number", "dr amount", "cr amount", "balance", "description"])
    assert broker.is_money(["date", "narration", "debit", "credit", "balance"])
    assert not broker.is_money([h.lower() for h in HISTORY]) and not broker.is_money(["date", "scrip", "debit qty", "credit qty", "balance"])
