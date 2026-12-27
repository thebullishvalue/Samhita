"""What shares moved between portfolios cost: worked out from where they came, whenever that was entered."""
from datetime import date
from decimal import Decimal as D

import pytest
from test_share import desk                                                 # noqa: F401

from core import moves                                                      # noqa: E402
from core.access import Guard                                               # noqa: E402
from core.engine import Lot, Txn                                            # noqa: E402
from core.ledger import Desk, EntryError, join                                        # noqa: E402


def lots(d, pid, name="Tie Ltd"):
    aid = next(k for k, a in d.assets().items() if a["name"] == name)
    return [(x.acquired, x.qty, x.cost) for x in d.book(pid).lots.get(aid, [])]


def line(d, pid, kind="TRANSFER_IN"):
    return next(r for r in d.register(("portfolio", pid)) if r["asset"] == "Tie Ltd" and r["kind"] == kind)


JAN, FEB, MAR = date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 3)


@pytest.fixture
def moved(desk):                                                            # noqa: F811
    desk.add(1, "BUY", "Tie Ltd", FEB, qty=10, amount=300)
    desk.add(1, "TRANSFER_OUT", "Tie Ltd", MAR, qty=10, to=2)
    return desk


def test_an_older_purchase_entered_later_goes_with_the_move(moved):
    moved.add(1, "BUY", "Tie Ltd", JAN, qty=6, amount=60)
    assert lots(moved, 2) == [(JAN, 6, 60), (FEB, 4, 120)] and lots(moved, 1) == [(FEB, 6, 180)]
    r = line(moved, 2)
    assert (r["qty"], r["amount"], r["price"], r["acquired"]) == ("10", "180", "18", "2025-01-01") and line(moved, 1, "TRANSFER_OUT")["amount"] == "180"
    moved.take_back(moved.step, "x")
    assert lots(moved, 2) == [(FEB, 10, 300)] and lots(moved, 1) == []


def test_a_purchase_mended_or_missing(moved):
    buy = next(t for t in moved.txns(1) if t.kind == "BUY" and t.date == FEB)
    moved.edit(buy.id, day=FEB, qty=10, price=20, amount=200)
    assert lots(moved, 2) == [(FEB, 10, 200)]
    moved.delete([buy.id])
    assert lots(moved, 2) == [(FEB, 10, 300)]                               # nothing better is known than what was entered
    assert line(moved, 2)["amount"] == "300"


def test_shares_moved_on_twice_cost_what_they_did_at_first(moved):
    third = moved.save_portfolio(1, "Tara")
    moved.add(2, "TRANSFER_OUT", "Tie Ltd", date(2025, 4, 1), qty=8, to=third)
    moved.add(1, "BUY", "Tie Ltd", JAN, qty=5, amount=50)
    assert lots(moved, third) == [(JAN, 5, 50), (FEB, 3, 90)] and lots(moved, 2) == [(FEB, 2, 60)] and lots(moved, 1) == [(FEB, 5, 150)]


def test_a_portfolio_deleted_leaves_what_it_gave_as_it_was(moved):
    moved.add(1, "BUY", "Tie Ltd", JAN, qty=6, amount=60)
    sid = moved.save_strategy(1, "Core")
    moved.assign(sid, [line(moved, 2)["id"]])
    was = lots(moved, 2)
    moved.delete_portfolio(1)
    assert lots(moved, 2) == was and moved.record.con.execute("SELECT count(*) FROM assignment WHERE strategy_id=?", (sid,)).fetchone()[0] == 2


def test_a_strategy_has_the_part_it_was_given_of_a_move_of_several_purchases(moved):
    moved.add(1, "BUY", "Tie Ltd", JAN, qty=6, amount=60)
    sid, tid = moved.save_strategy(1, "Core"), line(moved, 2)["id"]
    moved.assign(sid, [tid], 7)
    from core.strategy import part
    mine = part(moved.txns(2), {tid: D(7)})
    assert [(t.acquired, t.qty, t.amount) for t in mine] == [(JAN, 6, 60), (FEB, 1, 30)]
    r, = [r for r in moved.register(("strategy", sid)) if r["kind"] == "TRANSFER_IN"]
    assert (r["qty"], r["amount"]) == ("7", "90")


def test_who_sees_only_where_they_went_sees_the_same_cost(moved):
    moved.add(1, "BUY", "Tie Ltd", JAN, qty=6, amount=60)
    code = moved.add_user("r@example.com", "user", [{"portfolio_id": 2, "can_read": 1}])
    other = Desk(moved.record, join(moved.record, Guard(), "r@example.com", code, "another password"))
    assert [p["id"] for p in other.portfolios()] == [2] and lots(other, 2) == lots(moved, 2) == [(JAN, 6, 60), (FEB, 4, 120)]


def test_there_and_back_in_one_day(desk):                                   # noqa: F811
    desk.add(1, "BUY", "Tie Ltd", JAN, qty=6, amount=60)
    desk.add(1, "BUY", "Tie Ltd", MAR, qty=6, amount=600)
    desk.add(1, "TRANSFER_OUT", "Tie Ltd", MAR, qty=8, to=2)
    desk.add(2, "TRANSFER_OUT", "Tie Ltd", MAR, qty=6, to=1)
    assert lots(desk, 1) == [(JAN, 6, 60), (MAR, 4, 400)] and lots(desk, 2) == [(MAR, 2, 200)]


def test_one_purchase_in_pieces_is_told_as_one():
    line = Txn(9, MAR, "TRANSFER_IN", 1, D(5), D(1), D(5), JAN, None, D(5))
    out = Txn(8, MAR, "TRANSFER_OUT", 1, D(5), amount=D(5))
    of = lambda day, qty, cost: Lot(day, D(qty), D(cost), 1, False, 1, D(qty))                # noqa: E731
    got = moves._shared(moves.Move(out, 1, [(2, line)]), [of(JAN, 1, 12), of(JAN, 2, 24), of(JAN, 1, 15), of(FEB, 1, 15)])[9]
    assert [(t.acquired, t.qty, t.amount, t.ratio) for t in got] == [(JAN, 3, 36, 3), (JAN, 1, 15, 1), (FEB, 1, 15, 1)]


def test_a_refusal_names_the_portfolio_that_is_locked(moved):
    other = next(p["name"] for p in moved.portfolios() if p["id"] == 2)
    moved.lock_portfolio(2, True)
    with pytest.raises(EntryError, match=f"{other} is locked"):
        moved.delete([line(moved, 1, "TRANSFER_OUT")["id"]])
    moved.add(1, "BUY", "Tie Ltd", JAN, qty=6, amount=60)               # the first may still be mended, and the cost follows
    assert lots(moved, 2) == [(JAN, 6, 60), (FEB, 4, 120)]
