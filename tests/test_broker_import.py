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
    desk.import_rows(pid, rows, "a.xlsx", "Zerodha tradebook", names=names, account="AB1234")
    assert kept(desk, pid) == [("2025-05-05", "BUY", "Alpha Industries", D(40), D(103))]
    assert desk.account("Zerodha tradebook", "AB1234") == pid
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
    assert t.kind == "Trade History Cash" and t.mended == 2 and len(t.aside) == 1
    assert [(r.kind, r.qty) for r in t.rows] == [("SELL", 10), ("SELL", 5), ("BUY", 2)]
    assert t.rows[2].brokerage == 1 and t.rows[2].amount == 201


def test_an_unknown_file_is_read_once_its_columns_are_matched(desk):
    data = b"My broker\nDeal Date,Security,Deal,Qty,Rate\n03/03/2025,Alpha,Purchase,10,100\n04/03/2025,Alpha,Sale,4,110\n"
    sheet = importers.trades("x.csv", data)
    assert not sheet or not sheet[0].kind
    sheet = broker.open_sheet("x.csv", data)[0]
    cols = broker.guess(sheet.head) | {"side": 2}
    desk.save_template(sheet.sign, "Mine", cols)
    kind, columns = desk.templates()[sheet.sign]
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
    assert desk.spread_charges(pid, *year, True) == 1 and amount() == 1007        # STT is no cost by tax law
    assert desk.spread_charges(pid, *year, True) == 0
    desk.spread_charges(pid, *year, False)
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
    made = {k: statements.build(k, desk, at, since, until, held) for k in statements.KINDS_OF}
    for r in made.values():
        assert {len(x) for x in r.rows} == {len(r.head)} == {len(r.places)} and as_csv(r)
    assert made["Portfolio summary"].rows[-1][-1] == 1200
    assert made["Transaction-wise returns"].rows[-1][9] == 800 and [r[1] for r in made["Transaction-wise returns"].rows[:-1]] == ["Closed", "Open"]
    assert [r[2:] for r in made["Stock register"].rows] == [[10, 0, 4, 6]]       # a sale of what never came is not a movement
    assert [(r[0], r[4]) for r in made["Closing balance"].rows] == [("Alpha", 6)]


def test_a_csv_cell_that_looks_like_a_formula_stays_text():
    r = statements.Report("x", ["Asset name", "Quantity"], [["=1+1", D(-5)]], [0, 0], total=False)
    assert b"'=1+1,-5" in as_csv(r)
