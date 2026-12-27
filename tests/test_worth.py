"""The chart of value on Overview, and one name for one thing on every page. All names are invented."""

import re
import sys
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import engine, performance as pf  # noqa: E402
from test_ledger import buy, owner, rec, two  # noqa: E402, F401
from views import worth  # noqa: E402
from views.common import dated, day_of  # noqa: E402

DAYS = [date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 31), date(2024, 4, 30), date(2024, 5, 31)]


@pytest.fixture
def filled(owner, two):  # noqa: F811
    p, q = two[1], owner.save_portfolio(two[0], "Second", entity="E1")
    buy(owner, p, day=date(2024, 1, 10), qty=10, price=100)
    buy(owner, q, asset="Beta", day=date(2024, 2, 5), qty=5, price=40)
    owner.add_note(p, date(2024, 3, 4), [dict(side="SELL", asset="Alpha", qty=4, price=130)])
    owner.add(p, "TRANSFER_OUT", "Alpha", date(2024, 4, 2), qty=2, to=q)
    return owner, ("family", two[0]), {a["name"]: k for k, a in owner.assets().items()}


def test_every_day_in_one_reading_is_the_book_of_that_day(filled):
    desk, at, _ = filled
    for p in desk.members(at):
        got = engine.stood(desk.txns(p), DAYS)
        assert got == {d: {a: v for a, v in desk.book(p, d).holdings().items() if v[0]} for d in DAYS}


def test_value_and_cost_agree_with_holdings_on_the_same_day(filled):
    desk, at, ids = filled
    price = {ids["Alpha"]: 120, ids["Beta"]: 50}
    for x in pf.history(desk, at, DAYS, lambda a, d: D(price[a])):
        held = desk.holdings(at, {"name:Alpha": (120, 119), "name:Beta": (50, 50)}, x.day)
        assert (x.value, x.cost) == (sum(h.value for h in held), sum(h.cost for h in held)) and not x.at_cost
    assert [x.cost for x in pf.history(desk, at, DAYS, lambda a, d: None)] == [1000, 1200, 800, 800, 800]


def test_a_last_close_speaks_for_a_month_and_not_across_a_split(filled):
    desk, at, ids = filled
    beta = ids["Beta"]
    known = {(beta, DAYS[1]): D(60)}
    got = pf.history(desk, at, DAYS, lambda a, d: known.get((a, d)) if a == beta else D(100))
    assert [x.value for x in got] == [1000, 1000 + 300, 600 + 300, 600 + 200, 600 + 200]      # then at cost
    assert [x.at_cost for x in got][2:4] == [{}, {beta: 200}]
    owner_portfolio = next(p for p in desk.members(at) if desk.portfolio(p)["name"] == "Second")
    desk.add(owner_portfolio, "SPLIT", "Beta", date(2024, 3, 10), ratio=D(2))
    got = pf.history(desk, at, DAYS, lambda a, d: known.get((a, d)) if a == beta else D(100))
    assert got[2].at_cost == {beta: 200}


def test_the_days_read_are_the_same_tomorrow_and_few():
    begun, now = date(2018, 5, 17), date(2026, 12, 24)
    year, name = worth.points(begun, now, 1)
    assert name == "week-end closes" and {d.weekday() for d in year} == {4} and len(year) <= 53
    assert set(year[1:]) <= set(worth.points(begun, now + timedelta(days=1), 1)[0])
    every, name = worth.points(begun, now, None)
    assert name == "month-end closes" and every[0] == begun and all((d + timedelta(days=1)).day == 1 for d in every[1:]) and every[-1] == date(2026, 11, 30)
    assert set(worth.points(begun, now, 3)[0]) <= set(every)


@pytest.mark.parametrize("begun, first", [(date(2026, 12, 24), None), (date(2026, 12, 27), None), (date(2026, 12, 21), date(2026, 12, 21)), (date(2026, 3, 1), date(2026, 3, 1))])
def test_a_young_record(begun, first):
    some = worth.points(begun, date(2026, 12, 24), None)[0]
    assert (some[0] if some else None) == first and len(some) <= 60 and all(d < date(2026, 12, 24) for d in some)


def test_a_leap_day_has_a_year_before_it():
    assert worth.points(date(2018, 1, 1), date(2028, 2, 29), 1)[0][0] >= date(2027, 2, 28)


def test_a_day_without_prices_is_a_gap_in_the_value_only():
    some = [pf.Stood(d, D(300000), D(250000)) for d in DAYS]
    fig, unit = worth.figure(some, {DAYS[1]})
    assert unit == "₹ lakh" and list(fig.data[0].y) == [3, None, 3, 3, 3] and list(fig.data[1].y) == [2.5] * 5
    assert [t.name for t in fig.data] == ["Value", "Invested"] and not any(t.connectgaps for t in fig.data)
    fig, _ = worth.figure(some, {DAYS[3]})
    assert list(fig.data[0].marker.size) == [0, 0, 0, 0, 6] and not any(fig.data[1].marker.size)


def test_a_failed_day_is_not_asked_for_at_once_again(monkeypatch):
    asked = []
    monkeypatch.setattr(worth, "closes", lambda days: asked.extend(days) or {d: () for d in days if d != DAYS[0]})
    worth._silent().clear()
    assert worth._read(DAYS, lambda n: None) == {DAYS[0]} == worth._read(DAYS, lambda n: None)
    assert asked.count(DAYS[0]) == 2          # and once more in the same reading
    worth._silent().clear()


def test_the_change_is_named_after_its_own_day():
    on = date.today() - timedelta(days=400)
    assert day_of(None) == "Today" and day_of(on) == f"On {on:%d %b}"
    assert dated([dict(k="today", label="Today"), dict(k="gain", label="Gain")], on) == [dict(k="today", label=f"On {on:%d %b}"), dict(k="gain", label="Gain")]


def test_one_thing_has_one_name_on_every_page():
    """What a holding is worth, cost and weighs, and what it paid, are called the same on screen and in reports."""
    old = r'"(Net worth|Of the whole|Part of the whole %|Income|Put in|Taken out|Net put in|In all|Avg\. pur\. price|Amt\. invested|Curr\. price|Overall gain|Asset)"'
    for f in [*(ROOT / "views").glob("*.py"), ROOT / "core/performance.py", ROOT / "core/statements.py"]:
        text = f.read_text()
        found = [m.group() for m in re.finditer(old, text) if not text[m.end():].startswith(": {") and (f.name, m.group()) != ("importing.py", '"Asset"')]       # a group of reports; a file's own column
        assert not found, (f.name, found)


def test_the_page_renews_itself_and_the_indices_can_fail(monkeypatch):
    """The timer once stood on the reading of the indices: nothing was renewed, and a source that did not answer stopped the page."""
    import samhita as app
    text = (ROOT / "samhita.py").read_text("utf-8")
    assert "@st.fragment(run_every=60)\ndef _keep_current(" in text
    monkeypatch.setattr(app, "_tier1_yahoo_quote", lambda names: {})
    monkeypatch.setattr(app, "_tier2_yahoo_history", lambda names: {})
    assert app._indices("closed:1") == {}


@pytest.mark.parametrize("form, redrawn", [(False, 1), (True, 0)])
def test_a_renewal_does_not_close_a_form(monkeypatch, form, redrawn):
    import samhita as app
    done = []
    state = {"_form_open": form}
    monkeypatch.setattr(app, "_epoch", lambda: "open:2")
    monkeypatch.setattr(app, "_nse_open", lambda: True)
    monkeypatch.setattr(app, "resolve_quotes", lambda symbols: done.append(symbols))
    monkeypatch.setattr(app.st, "session_state", state)
    monkeypatch.setattr(app.st, "rerun", lambda: None)
    app._keep_current.__wrapped__("open:1", ("AAA",), False)
    assert len(done) == redrawn and ("_ledger_epoch" in state) == bool(redrawn)
