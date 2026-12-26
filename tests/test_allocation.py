"""What the money is made of. Portfolios and companies are invented; the indices are real."""

import sys
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import allocation as al                                           # noqa: E402
from core.ledger import Holding                                             # noqa: E402
from views import allocation as page                                        # noqa: E402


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


def test_whole_per_cents_add_up():
    assert al.whole([50.1, 34.4, 9.3, 4.1, 2.1]) == [50, 35, 9, 4, 2]
    assert sum(al.whole([33.3333, 33.3333, 33.3334])) == 100 and al.whole([]) == []


def held(n, name, value, cost, *parts):
    return Holding(n, name, name[:3].upper(), "EQ", D(1), D(cost), value=D(value), portfolio=1,
                   parts=[Holding(n, name, "", "EQ", D(1), D(c), value=D(v), portfolio=p) for p, v, c in parts])


BOOK = [held(1, "Alpha <Ltd>", 300, 100, (1, 270, 90), (2, 30, 10)), held(2, "House Nifty Auto ETF", 400, 500, (1, 400, 500)),
        held(3, "Other Nifty Auto ETF", 295, 395, (2, 295, 395)), held(4, "Beta", 5, 5, (2, 5, 5))]
KINDS = {1: al.COMPANY, 2: al.THEME, 3: al.THEME, 4: al.COMPANY}
DESK = SimpleNamespace(portfolio=lambda p: {"name": {1: "Asha", 2: "Ravi"}[p]})


def test_parts_are_of_the_whole_and_add_up_to_it():
    parts = al.gather([(KINDS[h.asset], h) for h in BOOK])
    assert [(p.name, p.of(D(1000), D(1000))) for p in parts] == [(al.THEME, (69.5, 89.5)), (al.COMPANY, (30.5, 10.5))]
    assert [x.asset for x in parts[0].inside] == [2, 3]
    assert al.Part("x").of(D(0), D(0)) == (0.0, 0.0)


def test_what_stands_out_is_said_with_its_figures():
    out = page.facts(DESK, BOOK, KINDS, {2: "Nifty Auto", 3: "nifty auto"})
    assert out[0] == ("<strong>Alpha &lt;Ltd&gt;</strong>, a single company, is 30% of the value. It was 10% of the cost. Asha holds 90% of it.", 1)
    assert out[1][0].endswith("Nifty Auto, 2 funds, 70%.") and len(out) == 2


def test_nothing_is_said_when_nothing_stands_out():
    assert page.facts(DESK, [BOOK[1]], KINDS, {2: "Nifty Auto"}) == []
