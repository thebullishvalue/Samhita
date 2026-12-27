"""Overview: what moved, and what needs the reader. All names are invented."""

import sys
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.ledger import Holding                                             # noqa: E402
from views import overview                                                  # noqa: E402


def held(n, today=0, source="market"):
    return Holding(n, f"Share {n}", f"S{n}", "EQ", D(10), D(100), source=source, value=D(200), today=D(today))


def test_what_moved_is_told_in_rupees_largest_first_each_way():
    up, down = overview.moved([held(1, 5), held(2, -50), held(3, 0), held(4, 90), held(5, -7)], 2)
    assert [h.asset for h in up] == [4, 1] and [h.asset for h in down] == [2, 5]
    assert overview.moved([held(1), held(2)]) == ([], [])


def desk(sales=(), write=True):
    return SimpleNamespace(unmatched=lambda at: list(sales), portfolios=lambda: [{"id": 1, "locked": False}], can=lambda p, right: write)


SALES = [dict(portfolio_id=1, asset=a, date=d, proceeds=D(500)) for a, d in (("Alpha <b>", 1), ("Alpha <b>", 1), ("Beta", 2), ("Gamma", 3))]


def test_a_sale_matched_in_two_parts_is_one_sale_and_names_are_escaped():
    (words, press, what), = overview.needs(desk(SALES), ("family", 1), [held(1)])
    assert "3 shares" in words and "₹2,000" in words
    assert "Alpha &lt;b&gt; was sold" in overview.needs(desk(SALES[:2]), ("family", 1), [held(1)])[0][0]
    assert press == "Resolve" and what == {"tab": "Unresolved"}


def test_one_share_at_cost_opens_its_price_and_several_the_list():
    assert overview.needs(desk(), ("family", 1), [held(7, source="cost")])[0][2] == {"dialog": {"kind": "price", "asset": 7}}
    assert overview.needs(desk(), ("family", 1), [held(7, source="cost"), held(8, source="cost")])[0][2] == {"tab": "Unresolved"}


def test_nothing_is_asked_of_one_who_may_not_do_it():
    assert overview.needs(desk(SALES, write=False), ("family", 1), [held(1, source="cost")]) == []
    assert overview.needs(desk(SALES), ("strategy", 1), []) == []


def test_a_sale_in_a_locked_portfolio_is_not_counted_with_what_can_be_settled():
    d = desk([*SALES, dict(portfolio_id=2, asset="Shut", date=1, proceeds=D(900))])
    words = overview.needs(d, ("family", 1), [held(1)])[0][0]
    assert "3 shares" in words and "₹2,000" in words and "₹900 in portfolios you cannot change" in words and "Shut" not in words
    assert overview.needs(desk([dict(portfolio_id=2, asset="Shut", date=1, proceeds=D(900))]), ("family", 1), [held(1)]) == []
