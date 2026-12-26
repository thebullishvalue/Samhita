"""The engine's rules, each on a small invented case or on a worked example from MProfit's help pages."""

import sys
import time
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.engine import Txn, flows, run, share_out, xirr  # noqa: E402

A, B = 1, 2


def book(*rows):
    out = []
    for i, (day, kind, asset, qty, amount, *more) in enumerate(rows, 1):
        extra = more[0] if more else {}
        out.append(Txn(i, date.fromisoformat(day), kind, asset, D(str(qty)), D(0), D(str(amount)), **extra))
    return out


def test_oldest_first_and_average_cost():
    b = run(book(("2024-01-01", "BUY", A, 100, 10000), ("2024-02-01", "BUY", A, 50, 6000),
                 ("2024-03-01", "SELL", A, 120, 18000)))
    assert [(m.qty, m.cost, m.proceeds) for m in b.matches] == [(100, 10000, 15000), (20, 2400, 3000)]
    assert b.held(A) == (30, 3600)


def test_same_day_trades_meet_first_and_the_old_shares_stay():
    b = run(book(("2024-01-01", "BUY", A, 10, 1000), ("2024-03-01", "SELL", A, 6, 720), ("2024-03-01", "BUY", A, 4, 440)))
    assert [(m.intraday, m.qty, m.cost) for m in b.matches] == [(True, 4, 440), (False, 2, 200)]
    assert b.held(A) == (8, 800)


def test_without_intraday_the_oldest_goes_first():
    rows = book(("2024-01-01", "BUY", A, 10, 1000), ("2024-03-01", "BUY", A, 4, 440), ("2024-03-01", "SELL", A, 4, 480))
    assert run(rows, intraday=False).matches[0].cost == 400


def test_bonus_waits_its_turn_at_no_cost():
    b = run(book(("2024-01-01", "BUY", A, 100, 5000), ("2024-02-01", "BONUS", A, 300, 0), ("2024-03-01", "SELL", A, 200, 4000)))
    assert [(m.qty, m.cost, m.acquired) for m in b.matches] == [(100, 5000, date(2024, 1, 1)), (100, 0, date(2024, 2, 1))]


def test_split_keeps_cost_and_date():
    b = run(book(("2024-01-01", "BUY", A, 10, 1000), ("2024-02-01", "SPLIT", A, 0, 0, {"ratio": D(5)})))
    assert b.held(A) == (50, 1000) and b.lots[A][0].acquired == date(2024, 1, 1)


@pytest.mark.parametrize("old,new", [({"ratio": D("0.9532")}, 0), ({"amount": D("9532")}, 468)])
def test_demerger_divides_cost_and_keeps_the_date(old, new):
    rows = book(("2020-01-01", "BUY", A, 100, 10000), ("2023-07-20", "DEMERGER", A, 0, 0),
                ("2023-07-20", "DEMERGER_IN", B, 100, new, {"link": A}))
    for k, v in old.items():
        setattr(rows[1], k, v)
    b = run(rows)
    assert b.held(A) == (100, D("9532")) and b.held(B) == (100, D("468"))
    assert b.lots[B][0].acquired == date(2020, 1, 1)


def test_merger_carries_cost_and_date():
    b = run(book(("2020-01-01", "BUY", B, 100, 5000), ("2021-01-01", "BUY", A, 50, 6000),
                 ("2023-07-13", "MERGER", A, 50, 0), ("2023-07-13", "MERGER_IN", B, 84, 0, {"link": A}),
                 ("2023-08-01", "SELL", B, 150, 30000)))
    assert [(m.qty, round(m.cost / m.qty, 2)) for m in b.matches] == [(100, 50), (50, D("71.43"))]
    assert b.held(A) == (0, 0)


def test_a_sale_with_no_purchase_is_listed_not_guessed():
    b = run(book(("2024-01-01", "BUY", A, 5, 500), ("2024-02-01", "SELL", A, 8, 1600), ("2024-03-01", "BUY", A, 4, 480)))
    assert [(s.qty, s.proceeds) for s in b.shorts] == [(3, 600)]
    assert b.held(A) == (4, 480)


def test_an_allotment_on_the_day_of_sale_is_no_intraday_trade():
    b = run(book(("2024-02-01", "IPO", A, 8, 800), ("2024-02-01", "SELL", A, 8, 1600)))
    assert [(m.intraday, m.cost) for m in b.matches] == [(False, 800)] and not b.shorts


def test_moved_shares_keep_their_first_date():
    b = run(book(("2024-01-01", "BUY", A, 10, 1500),
                 ("2024-02-01", "TRANSFER_IN", A, 5, 500, {"acquired": date(2019, 5, 1)}), ("2024-03-01", "SELL", A, 5, 900)))
    assert b.matches[0].acquired == date(2019, 5, 1) and b.held(A) == (10, 1500)


def test_as_of_a_date():
    rows = book(("2024-01-01", "BUY", A, 10, 1000), ("2024-02-01", "SELL", A, 10, 1200))
    assert run(rows, upto=date(2024, 1, 31)).held(A) == (10, 1000)
    assert run(rows).holdings() == {}


def test_charges_are_shared_to_the_paisa():
    assert share_out(D(500), [D(120000), D(90000)]) == [D("285.71"), D("214.29")]
    assert sum(share_out(D("0.05"), [D(1)] * 3)) == D("0.05")


def test_yearly_return():
    assert xirr([(date(2023, 1, 1), -100), (date(2024, 1, 1), 110)]) == pytest.approx(0.10)
    assert xirr([(date(2023, 1, 1), -100), (date(2024, 1, 1), 40)]) == pytest.approx(-0.60)
    assert xirr([(date(2023, 1, 1), -100)]) is None


def test_ten_years_of_fifty_thousand_rows():
    rows = [Txn(i, date(2015 + i // 5000, 1 + i % 12, 1 + i % 28), "SELL" if i % 3 == 2 else "BUY", i % 200, D(10), D(0), D(1000))
            for i in range(50_000)]
    start = time.perf_counter()
    run(rows)
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize("new, old", [(1, 3), (3, 7), (2, 3), (1, 6)])
def test_a_consolidation_sold_whole_leaves_nothing_behind(new, old):
    rows = [(f"2024-01-0{n}", "BUY", A, 42, 100) for n in range(1, 8)]
    b = run(book(*rows, ("2024-02-01", "SPLIT", A, 0, 0, {"ratio": D(new) / D(old)}), ("2024-02-02", "SELL", A, 294 * new // old, 900)))
    assert not b.shorts and not b.lots and sum(m.cost for m in b.matches) == 700


def test_a_merged_share_sold_whole_leaves_nothing_behind():
    rows = [(f"2024-01-0{n}", "BUY", A, 6 + n, 100) for n in range(1, 8)]
    b = run(book(*rows, ("2024-02-01", "MERGER", A, 0, 0, {"link": B}), ("2024-02-01", "MERGER_IN", B, 10, 0, {"link": A}), ("2024-02-02", "SELL", B, 10, 900)))
    assert not b.shorts and not b.lots


def test_two_shares_demerged_from_one_on_a_day():
    c = 3
    b = run(book(("2024-01-01", "BUY", A, 10, 100), ("2024-02-01", "DEMERGER", A, 0, 0, {"link": B, "ratio": D("0.6")}), ("2024-02-01", "DEMERGER_IN", B, 10, 0, {"link": A}),
                 ("2024-02-01", "DEMERGER", A, 0, 0, {"link": c, "ratio": D("0.5")}), ("2024-02-01", "DEMERGER_IN", c, 20, 0, {"link": A})))
    assert b.holdings() == {A: (10, 30), B: (10, 40), c: (20, 30)}


def test_a_demerger_from_bonus_shares_that_cost_nothing():
    b = run(book(("2024-01-01", "BONUS", A, 10, 0), ("2024-02-01", "DEMERGER", A, 0, 0, {"link": B, "ratio": D("0.6")}), ("2024-02-01", "DEMERGER_IN", B, 5, 0, {"link": A})))
    assert b.held(B) == (5, 0) and b.held(A) == (10, 0)


def test_a_profit_never_reads_as_a_loss():
    """Money in and out many times has several rates that net to nothing: the one on the side of what was earned is given."""
    cash = [(date(2023, 1, 2), -100), (date(2023, 1, 5), 104), (date(2024, 3, 1), -5000), (date(2024, 3, 6), 4950), (date(2024, 9, 2), -300), (date(2024, 9, 4), 380)]
    got = xirr(cash)
    assert sum(a for _, a in cash) > 0 and got > 0
    assert abs(sum(a / (1 + got) ** ((x - date(2023, 1, 2)).days / 365) for x, a in cash)) < 0.01
    lost = [(x, -a) for x, a in cash]
    assert xirr(lost) is None or xirr(lost) < 0


def test_a_loss_in_two_days_is_nearly_all_of_it_a_year():
    got = xirr([(date(2025, 1, 1), -100), (date(2025, 1, 3), 90)])
    assert -1 < got < -0.9999
    assert xirr([(date(2025, 1, 1), -100), (date(2025, 6, 3), 100)]) == 0
    assert xirr([(date(2025, 1, 1), -100), (date(2025, 1, 1), 110)]) is None


def test_a_demerged_shares_return_begins_when_the_old_one_was_bought():
    """As MProfit has it: its part of the cost was paid then."""
    txns = [Txn(1, date(2023, 1, 2), "BUY", 1, D(10), D(100), D(1000)), Txn(2, date(2024, 1, 2), "DEMERGER", 1, ratio=D("0.8"), link=2),
            Txn(3, date(2024, 1, 2), "DEMERGER_IN", 2, D(10), link=1), Txn(4, date(2025, 1, 1), "SELL", 2, D(10), D(24), D(242))]
    book = run(txns)
    new = flows(txns, book, 2)
    assert (date(2023, 1, 2), D(-200)) in new and abs(xirr(new) - 0.1) < 0.001
    assert sum(a for _, a in flows(txns, book, 1)) == D(-800)
