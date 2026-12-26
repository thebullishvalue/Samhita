"""One step back: whatever was entered, edited or deleted can be put as it was, and nothing that has changed since is overwritten. All invented."""

import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.ledger import Desk, EntryError, Row, create_owner                    # noqa: E402
from core.schema import migrate                                                # noqa: E402
from core.store import Record                                                  # noqa: E402
from test_store_access import Memory                                           # noqa: E402

DAY = date(2026, 1, 5)


@pytest.fixture
def desk():
    rec = Record(Memory(), migrate)
    rec.open()
    d = Desk(rec, create_owner(rec, "o@example.com", "a long password"))
    d.add_family("Rao")
    a = d.save_portfolio(1, "Asha")
    d.save_portfolio(1, "Ravi")
    d.import_rows(a, [Row(1, DAY, "BUY", "Alpha", D(100), D(10), D(1000), symbol="ALPHA"), Row(2, date(2026, 2, 5), "SELL", "Alpha", D(20), D(12), D(240), symbol="ALPHA")], "a.csv", "t")
    d.save_strategy(1, "Long", False)
    d.assign(1, [1])
    return d


def whole(d):
    return {t: [tuple(r) for r in d.record.con.execute(f"SELECT * FROM {t} ORDER BY 1, 2")] for t in ("txn", "assignment", "trade", "asset")}


def works(d):
    return {"edit": lambda: d.edit(1, day=date(2026, 1, 6), qty=90, price=10, amount=900),
            "delete": lambda: d.delete([1, 2]),
            "add": lambda: d.add(1, "IPO", "Gamma", DAY, qty=5, price=100),
            "note": lambda: d.add_note(1, DAY, [{"side": "BUY", "asset": "Delta", "qty": 1, "price": 5}, {"side": "SELL", "asset": "Alpha", "qty": 1, "price": 5}], stt=1, stamp=1),
            "transfer": lambda: d.add(1, "TRANSFER_OUT", "Alpha", date(2026, 3, 1), qty=10, to=2),
            "merger": lambda: d.add(1, "MERGER", "Alpha", date(2026, 3, 1), other="Omega", other_qty=8)}


@pytest.mark.parametrize("what", ["edit", "delete", "add", "note", "transfer", "merger"])
def test_a_step_is_taken_back_whole(desk, what):
    d = desk
    before = whole(d)
    works(d)[what]()
    assert whole(d) != before
    d.take_back(d.step, what)
    assert whole(d) == before


def test_charges_go_back_too(desk):
    works(desk)["note"]()
    before = whole(desk)
    ids = [r["id"] for r in desk.register(("portfolio", 1)) if r["levies"]]
    assert desk.spread_charges(ids, False) == 2
    desk.take_back(desk.step, "charges")
    assert whole(desk) == before


def test_what_changed_since_is_not_overwritten(desk):
    desk.edit(1, day=DAY, qty=90, price=10, amount=900)
    step = desk.step
    desk.edit(1, day=DAY, qty=80, price=10, amount=800)
    with pytest.raises(EntryError):
        desk.take_back(step, "edit")
    desk.delete([2])
    step = desk.step
    desk.add(1, "DIVIDEND", "Alpha", DAY, amount=5)     # takes the number that was free
    with pytest.raises(EntryError):
        desk.take_back(step, "delete")
    desk.delete([1])
    step = desk.step
    desk.undo_import(1)
    with pytest.raises(EntryError):
        desk.take_back(step, "delete")
    desk.add(1, "DIVIDEND", "Alpha", DAY, amount=7)
    step = desk.step
    desk.lock_portfolio(1, True)
    with pytest.raises(EntryError):
        desk.take_back(step, "add")


def test_a_price_left_out_is_not_taken_for_nothing(desk):
    with pytest.raises(EntryError):
        desk.add(1, "IPO", "Gamma", DAY, qty=5, price=" ")
    desk.add(1, "IPO", "Gamma", DAY, qty=5, price="0")


def test_someone_who_sees_a_part_reads_part_of_the_name(desk):
    from views.common import scope_name
    assert scope_name(desk, ("family", 1)) == "Rao"
    code = desk.add_user("p@example.com", "user", [{"portfolio_id": 1, "can_read": 1}])
    assert code
    uid = next(u["id"] for u in desk.users() if u["email"] == "p@example.com")
    assert scope_name(Desk(desk.record, uid), ("family", 1)) == "Part of Rao"


@pytest.mark.parametrize("locked", [False, True])
def test_a_locked_portfolio_offers_nothing_new(desk, monkeypatch, locked):
    from views import portfolio
    desk.lock_portfolio(1, locked)
    seen = []
    monkeypatch.setattr(portfolio, "ledger_table", lambda columns, groups, **kw: seen.extend(groups))
    held = desk.holdings(("portfolio", 1), {"ALPHA": (12.0, 11.0)})
    portfolio.table(desk, held, [], ("portfolio", 1))
    assert ["write" in r["can"] for g in seen for r in g["rows"]] == [not locked]


def test_a_strategy_given_since_is_not_lost(desk):
    desk.edit(1, day=DAY, qty=90, price=10, amount=900)
    step = desk.step
    desk.save_strategy(1, "Second", False)
    desk.assign(2, [1])
    with pytest.raises(EntryError):
        desk.take_back(step, "edit")
    assert len(whole(desk)["assignment"]) == 2


def test_a_line_that_came_in_again_is_not_doubled(desk):
    rows = [Row(1, DAY, "BUY", "Alpha", D(100), D(10), D(1000), symbol="ALPHA")]
    desk.delete([1])
    step = desk.step
    desk.import_rows(1, rows, "a.csv", "t")
    with pytest.raises(EntryError):
        desk.take_back(step, "delete")


def test_a_name_that_was_there_before_stays(desk):
    desk.delete([1, 2])
    desk.add(1, "IPO", "Gamma", DAY, qty=5, price=100)
    gamma = next(r["id"] for r in desk.register(("portfolio", 1)))
    desk.delete([gamma])
    before = whole(desk)
    desk.add(1, "IPO", "Gamma", DAY, qty=5, price=100)
    desk.take_back(desk.step, "add")
    assert whole(desk) == before


def test_a_file_with_a_name_that_cannot_be_is_refused_before_anything_is_made(desk):
    rows = [Row(7, DAY, "BUY", "L" * 300, D(1), D(1), D(1))]
    with pytest.raises(EntryError, match="Line 7"):
        desk.plan(None, rows)


def test_files_are_read_however_excel_wrote_them():
    from core.importers import broker, trades
    text = "Symbol,Trade Date,Trade Type,Quantity,Price\nALPHA,2026-01-05,buy,10,100\n"
    for how in ("utf-8", "utf-8-sig", "utf-16"):
        assert [r.qty for r in broker.read(trades("a.csv", text.encode(how))).rows] == [10]
    assert broker._day(46027) == DAY                    # a day in a cell not marked as one
    with pytest.raises(EntryError):
        broker._day(12)
