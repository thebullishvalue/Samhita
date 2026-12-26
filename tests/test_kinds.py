"""What kind each holding is, and the list grouped by it. Portfolios and companies are invented; the indices are real."""

import sys
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import kinds as al                                           # noqa: E402
from core.ledger import Holding                                             # noqa: E402
from views import portfolio as page                                         # noqa: E402


@pytest.mark.parametrize("name, isin, kind", [
    ("Alpha Bank", "INE000A01010", al.COMPANY), ("Alpha Gold Loans", "INE000A01011", al.COMPANY), ("House Nifty 50 ETF", "INF1", al.BROAD), ("House Nifty Next 50 ETF", "INF1", al.BROAD),
    ("House BSE Sensex ETF", "INF1", al.BROAD), ("House Nifty Midcap 150 ETF", "INF1", al.BROAD), ("House Nifty Smallcap 250", "INF1", al.BROAD), ("House Nifty50 Equal Weight ETF", "INF1", al.BROAD),
    ("House Nifty PSU Bank ETF", "INF1", al.THEME), ("House Nifty Midcap 150 Momentum 50 ETF", "INF1", al.THEME), ("House Nifty Commodities ETF", "INF1", al.THEME),
    ("House NASDAQ 100 ETF", "INF1", al.ABROAD), ("House S&P 500 Top 50 ETF", "INF1", al.ABROAD), ("House Gold ETF", "INF1", al.METAL), ("House Silver BeES", "INF1", al.METAL),
    ("House Liquid ETF", "INF1", al.DEBT), ("House Bharat Bond ETF", "INF1", al.DEBT)])
def test_each_kind_is_told_from_the_name(name, isin, kind):
    assert al.kind_of(name, isin) == kind


@pytest.mark.parametrize("one, other", [("House Nifty PSU Bank ETF", "Another Nifty PSU Bank ETF Growth Plan"), ("House BSE Sensex ETF", "Another Sensex ETF"), ("A Nifty50 ETF", "B Nifty 50 Index Fund")])
def test_two_funds_of_one_index_are_seen_to_be_alike(one, other):
    assert al.follows(one).casefold() == al.follows(other).casefold()


def test_the_exchanges_word_is_taken_when_the_name_does_not_say():
    assert al.follows("House Bees", "Nifty Pharma TRI") == "Nifty Pharma"
    assert al.follows("House Something ETF") == "House Something ETF"


def held(n, name, value, cost, *parts):
    return Holding(n, name, name[:3].upper(), "EQ", D(1), D(cost), value=D(value), portfolio=1,
                   parts=[Holding(n, name, "", "EQ", D(1), D(c), value=D(v), portfolio=p) for p, v, c in parts])


BOOK = [held(1, "Alpha <Ltd>", 300, 100, (1, 270, 90), (2, 30, 10)), held(2, "House Nifty Auto ETF", 400, 500, (1, 400, 500)),
        held(3, "Other Nifty Auto ETF", 295, 395, (2, 295, 395)), held(4, "Beta", 5, 5, (2, 5, 5))]
KINDS = {1: al.COMPANY, 2: al.THEME, 3: al.THEME, 4: al.COMPANY}
DESK = SimpleNamespace(portfolio=lambda p: {1: {"name": "Asha", "entity": "Asha"}, 2: {"name": "Ravi", "entity": None}}[p])


def sums(by):
    return [(name, [h.asset for h in some], sum(h.value for h in some)) for name, some in page.grouped(DESK, BOOK, by)]


def test_the_list_is_grouped_and_every_grouping_adds_up_to_the_same(monkeypatch):
    monkeypatch.setattr(page, "kinds", lambda desk: KINDS)
    assert sums("kind") == [(al.THEME, [2, 3], 695), (al.COMPANY, [1, 4], 305)]
    assert sums("portfolio") == [("Asha", [1, 2], 670), ("Ravi", [1, 3, 4], 330)]
    assert [x[0] for x in sums("person")] == ["Asha", "No person set"]
    assert sums("") == [("", [1, 2, 3, 4], 1000)] and page.grouped(DESK, [], "") == []
