"""Corporate actions on the record, and gains under the law of each day. MProfit's own worked examples are here with its figures; every
other name and figure is invented."""

import io
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import corporate, engine, tax  # noqa: E402
from core.actions import Action  # noqa: E402
from core.access import AccessError  # noqa: E402
from core.engine import Txn  # noqa: E402
from core.ledger import EntryError, NothingNew, Row  # noqa: E402
from core.reports import excel, pdf  # noqa: E402
from core.statements import EARNED, KINDS_OF, Choice, build  # noqa: E402
from test_ledger import buy, member, owner, rec, two  # noqa: E402, F401

EQ = lambda a: "EQUITY"                                                                                               # noqa: E731
NO = lambda a: None                                                                                                   # noqa: E731


def T(i, day, kind, asset, qty=0, amount=0, **kw):
    return Txn(i, date.fromisoformat(day), kind, asset, D(str(qty)), D(0), D(str(amount)), **kw)


def gains(txns, cls=EQ, fair=NO, **kw):
    return tax.gains(txns, engine.run(txns), cls, fair, **kw)


# ── MProfit's worked examples ────────────────────────────────────────────────────────────────────────────────────────
def test_mprofit_s_demerger():
    rows = gains([T(1, "2023-01-02", "BUY", 1, 100, 10000), T(2, "2023-07-20", "DEMERGER", 1, link=2, ratio=D("0.9532")),
                  T(3, "2023-07-20", "DEMERGER_IN", 2, 100, link=1), T(4, "2024-03-14", "SELL", 1, 100, 20000)])
    assert [(g.cost / g.qty, g.rule.term, g.rule.rate) for g in rows] == [(D("95.32"), "Long term", "10%")]


def test_mprofit_s_merger():
    rows = gains([T(1, "2022-01-05", "BUY", 1, 100, 5000), T(2, "2022-01-06", "BUY", 2, 50, 6000), T(3, "2023-07-13", "MERGER", 2, 50, link=1),
                  T(4, "2023-07-13", "MERGER_IN", 1, 84, link=2), T(5, "2024-03-16", "SELL", 1, 150, 75000)])
    assert [(g.qty, round(g.cost / g.qty, 2)) for g in rows] == [(100, D(50)), (50, D("71.43"))]


def test_mprofit_s_price_of_2018():
    rows = gains([T(1, "2016-03-16", "BUY", 1, 100, 110000), T(2, "2024-02-14", "SELL", 1, 50, 75000)], fair=lambda a: D("1166.60"))
    assert [(g.cost / g.qty, g.fair / g.qty) for g in rows] == [(D("1166.60"), D("1166.60"))]


def test_mprofit_s_bonus_stripping():
    t = [T(1, "2023-11-01", "BUY", 1, 100, 5000), T(2, "2024-01-02", "BONUS", 1, 300), T(3, "2024-02-10", "SELL", 1, 100, 2000)]
    assert [g.gain for g in gains(t)] == [0]
    assert [g.gain for g in gains(t, stripping=False)] == [-3000]


# ── bonus stripping, further ─────────────────────────────────────────────────────────────────────────────────────────
def test_the_lost_loss_is_the_cost_of_the_bonus_shares():
    t = [T(1, "2023-11-01", "BUY", 1, 100, 5000), T(2, "2024-01-02", "BONUS", 1, 300), T(3, "2024-02-10", "SELL", 1, 100, 2000),
         T(4, "2024-06-01", "SPLIT", 1, ratio=D(2)), T(5, "2025-03-01", "SELL", 1, 300, 6000)]
    assert [(g.cost, g.gain) for g in gains(t)] == [(2000, 0), (1500, 4500)]


@pytest.mark.parametrize("bought, sold, kept", [("2023-10-01", "2024-02-10", True), ("2023-11-01", "2024-10-03", True), ("2023-10-02", "2024-10-02", False)])
def test_stripping_has_its_days(bought, sold, kept):
    t = [T(1, bought, "BUY", 1, 100, 5000), T(2, "2024-01-02", "BONUS", 1, 300), T(3, sold, "SELL", 1, 100, 2000)]
    assert (gains(t)[0].gain == -3000) is kept


def test_no_stripping_once_the_bonus_shares_are_sold_or_there_is_a_gain():
    t = [T(1, "2023-11-01", "BUY", 1, 100, 5000), T(2, "2024-01-02", "BONUS", 1, 100), T(3, "2024-02-10", "SELL", 1, 200, 4000)]
    assert [g.gain for g in gains(t)] == [-3000, 2000]     # all sold together: none of the bonus shares was kept
    assert gains([t[0], t[1], T(3, "2024-02-10", "SELL", 1, 100, 9000)])[0].gain == 4000


# ── 31 January 2018 ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("paid, fair, sold, cost", [(100, 150, 120, 120), (100, 150, 90, 100), (200, 150, 300, 200), (100, 150, 300, 150)])
def test_the_cost_allowed(paid, fair, sold, cost):
    assert gains([T(1, "2015-01-01", "BUY", 1, 1, paid), T(2, "2020-01-01", "SELL", 1, 1, sold)], fair=lambda a: D(fair))[0].cost == cost


def test_that_day_s_price_follows_splits_mergers_and_demergers():
    t = [T(1, "2015-01-01", "BUY", 1, 100, 1000), T(2, "2019-01-01", "SPLIT", 1, ratio=D(10)), T(3, "2020-01-01", "MERGER", 1, 1000, link=2),
         T(4, "2020-01-01", "MERGER_IN", 2, 500, link=1), T(5, "2021-01-01", "DEMERGER", 2, link=3, ratio=D("0.75")),
         T(6, "2021-01-01", "DEMERGER_IN", 3, 500, link=2), T(7, "2022-01-01", "SELL", 2, 250, 10 ** 6), T(8, "2022-01-01", "SELL", 3, 500, 10 ** 6)]
    asked = []
    rows = gains(t, fair=lambda a: asked.append(a) or D(200))
    assert [g.fair for g in rows] == [D(7500), D(5000)] and set(asked) == {1}      # 20,000 that day: three quarters stayed, half of it sold
    early = [T(1, "2015-01-01", "BUY", 1, 100, 1000), T(2, "2017-01-01", "SPLIT", 1, ratio=D(10)), T(3, "2020-01-01", "SELL", 1, 1000, 10 ** 6)]
    assert gains(early, fair=lambda a: D(20))[0].fair == 20000


def test_a_price_not_known_is_said():
    assert "not known" in gains([T(1, "2015-01-01", "BUY", 1, 1, 100), T(2, "2020-01-01", "SELL", 1, 1, 200)])[0].note


def test_that_day_s_prices_are_found_by_the_present_symbol():
    day = pd.DataFrame({"SYMBOL": ["OLD", "B"], "ISIN": ["INE000000001", "INE000000002"], "HIGH": [10.5, 20.0]})
    assets = [{"id": 1, "symbol": "NEW", "isin": "INE999999999"}, {"id": 2, "symbol": "X", "isin": "INE000000002"}, {"id": 3, "symbol": "NEW", "isin": ""},
              {"id": 4, "symbol": "Z", "isin": ""}]
    assert tax.fair_prices(assets, day, lambda s, d: {"OLD": "NEW"}.get(s, s), {3: D(7)}) == {1: D("10.5"), 2: D("20.0"), 3: D(7)}


def test_each_old_purchase_has_its_own_line_in_the_schedule(owner, two):  # noqa: F811
    p = two[1]
    owner.add_note(p, date(2015, 5, 4), [dict(side="BUY", asset="Alpha", qty=100, price=100)])
    owner.add_note(p, date(2016, 5, 4), [dict(side="BUY", asset="Alpha", qty=100, price=300)])
    owner.add_note(p, date(2025, 5, 5), [dict(side="SELL", asset="Alpha", qty=200, price=500)])
    r = build("Schedule 112A", owner, ("portfolio", p), date(2025, 4, 1), date(2026, 3, 31), [], Choice(EQ, lambda a: D(200)))
    assert [(x[4], x[7], x[8], x[9], x[14]) for x in r.rows[:-1]] == [(100, 20000, 10000, 20000, 30000), (100, 30000, 30000, 20000, 20000)]
    assert all(x[7] == max(x[8], x[9]) and x[9] == min(x[6], x[11]) for x in r.rows[:-1])       # what the return works out by itself
    for kind in ("Schedule 112A", "Capital gains summary", "ClearTax format", "Winman format", "Capital gains, ITR format"):
        assert "not known" in build(kind, owner, ("portfolio", p), date(2025, 4, 1), date(2026, 3, 31), [], Choice(EQ, NO)).note, kind


def test_a_stripped_loss_reaches_what_is_held_and_the_tax_programs(owner, two):  # noqa: F811
    p = two[1]
    owner.add_note(p, date(2025, 5, 5), [dict(side="BUY", asset="Alpha", qty=100, price=50)])
    owner.add(p, "BONUS", "Alpha", date(2025, 6, 2), qty=300)
    owner.add_note(p, date(2025, 7, 1), [dict(side="SELL", asset="Alpha", qty=100, price=20)])
    at, days = ("portfolio", p), (date(2025, 4, 1), date(2026, 3, 31))
    assert build("ClearTax format", owner, at, *days, [], Choice(EQ, NO)).rows[0][4] == 2000
    assert build("ClearTax format", owner, at, *days, [], Choice(EQ, NO, stripping=False)).rows[0][4] == 5000
    held = owner.holdings(at, {}, days[1])
    held[0].price = D(30)
    assert build("Unrealised capital gains", owner, at, *days, held, Choice(EQ, NO)).rows[0][4:7] == [3000, 9000, 6000]


def test_the_inflation_index_raises_an_old_fund_s_cost():
    t = [T(1, "2012-05-02", "BUY", 1, 10, 20000), T(2, "2024-05-02", "SELL", 1, 10, 50000)]
    g = gains(t, cls=lambda a: "OTHER")[0]
    assert (g.cost, g.bought) == (D(36300), 20000)
    assert gains([t[0], T(2, "2024-08-01", "SELL", 1, 10, 50000)], cls=lambda a: "OTHER")[0].cost == 20000


# ── the rules by their dates ─────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("cls, bought, sold, term, rate, section", [
    ("EQUITY", "2024-01-10", "2025-01-10", "Short term", "20%", "111A"), ("EQUITY", "2024-01-10", "2025-01-11", "Long term", "12.5%", "112A"),
    ("EQUITY", "2024-02-29", "2025-03-01", "Long term", "12.5%", "112A"), ("EQUITY", "2024-01-10", "2024-07-22", "Short term", "15%", "111A"),
    ("EQUITY", "2023-01-10", "2024-07-22", "Long term", "10%", "112A"), ("EQUITY", "2016-01-10", "2018-03-31", "Not taxed", "Nil", "10(38)"),
    ("EQUITY", "2025-01-10", "2026-04-01", "Long term", "12.5%", "198"), ("EQUITY", "2026-01-10", "2026-04-01", "Short term", "20%", "196"),
    ("OTHER", "2023-05-01", "2025-03-31", "Short term", "Own rate", "Own rate"), ("OTHER", "2023-05-01", "2025-04-01", "Long term", "12.5%", "112"),
    ("OTHER", "2022-05-01", "2024-07-22", "Short term", "Own rate", "Own rate"), ("OTHER", "2022-05-01", "2024-07-23", "Long term", "12.5%", "112"),
    ("OTHER", "2020-05-01", "2024-07-22", "Long term", "20%, with indexation", "112"), ("DEBT", "2023-04-01", "2029-04-01", "Short term", "Own rate", "Own rate"),
    ("DEBT", "2023-03-31", "2026-04-01", "Long term", "12.5%", "197"),
])
def test_each_day_has_its_rule(cls, bought, sold, term, rate, section):
    r = tax.rule(cls, date.fromisoformat(bought), date.fromisoformat(sold))
    assert (r.term, r.rate, r.section) == (term, rate, section)


@pytest.mark.parametrize("name, isin, want", [
    ("Alpha Gold Loans Ltd", "", "EQUITY"), ("Beta Gold Finance", "INE000000001", "EQUITY"), ("Alpha Gold ETF", "", "OTHER"), ("Alpha Silver BeES", "", "OTHER"),
    ("Alpha Nasdaq 100 ETF", "INF000000001", "OTHER"), ("Alpha S&P 500 Top 50 ETF", "", "OTHER"), ("Alpha Nifty 50 ETF", "", "EQUITY"),
    ("Alpha S&P BSE 500 ETF", "", "EQUITY"), ("Alpha Liquid BeES", "", "DEBT"), ("Alpha Nifty 10 yr Benchmark G-Sec ETF", "", "DEBT"),
    ("Alpha ESG Sector Leaders ETF", "", "EQUITY"), ("Alpha Commodities ETF", "", "EQUITY"), ("Liquid Metals", "", "EQUITY")])
def test_what_a_fund_holds_tells_its_tax(name, isin, want):
    assert tax.class_of(name, isin) == want
    assert tax.class_of(name, isin, chosen="DEBT") == "DEBT"


def test_the_five_periods():
    assert [tax.period_of(date.fromisoformat(d)) for d in ("2025-04-01", "2025-06-15", "2025-06-16", "2025-09-15", "2025-12-15", "2025-12-16", "2026-01-01",
                                                          "2026-03-15", "2026-03-16", "2026-03-31")] == [0, 0, 1, 1, 2, 3, 3, 3, 4, 4]


def test_a_buyback_follows_its_days():
    def one(day):
        return gains([T(1, "2019-01-01", "BUY", 1, 10, 1000), T(2, day, "BUYBACK", 1, 10, 3000)])[0]
    assert (one("2023-01-01").rule.term, one("2025-01-01").gain, one("2026-05-01").gain) == ("Not taxed", -1000, 2000)
    assert [x.gross for x in tax.income([T(2, "2025-01-01", "BUYBACK", 1, 10, 3000), T(3, "2026-05-01", "BUYBACK", 1, 10, 3000)])] == [3000]


# ── corporate actions on the record ──────────────────────────────────────────────────────────────────────────────────
def act(kind, day, value, terms="t", **kw):
    return Action("ALPHA", date.fromisoformat(day), kind, D(str(value)), "words", terms, **kw)


def aid(desk, name="Alpha"):
    return next(k for k, a in desk.assets().items() if a["name"] == name)


def test_actions_build_on_each_other_and_apply_once(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=101, day=date(2024, 1, 1))
    buy(owner, p, qty=50, day=date(2024, 6, 3))             # bought on the ex-date: no dividend for these
    found = [act("DIVIDEND", "2024-09-02", 1), act("SPLIT", "2024-08-01", 10), act("BONUS", "2024-07-01", "0.5", "1:2"), act("DIVIDEND", "2024-06-03", 2)]
    sym = {aid(owner): "ALPHA"}
    due = owner.due([p], found, sym)
    assert [(d.kind, d.held, d.qty, d.amount, d.state) for d in due] == [
        ("DIVIDEND", 101, 0, 202, "new"), ("BONUS", 151, 75, 0, "new"), ("SPLIT", 226, 0, 0, "new"), ("DIVIDEND", 2260, 0, 2260, "new")]
    tid = owner.apply_actions(due, found, sym, "test")
    assert owner.book(p).held(aid(owner))[0] == 2260
    assert {d.state for d in owner.due([p], found, sym)} == {"here"}
    with pytest.raises(NothingNew):
        owner.apply_actions(due, found, sym, "again")
    assert [t["added"] for t in owner.tasks()] == [4]
    assert owner.undo_task(tid) == 4 and owner.book(p).held(aid(owner))[0] == 151 and not owner.tasks()
    with pytest.raises(EntryError):
        owner.undo_task(tid)


def test_what_was_left_out_changes_what_follows(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=100)
    found, sym = [act("BONUS", "2024-07-01", 1, "1:1"), act("DIVIDEND", "2024-08-01", 1)], {aid(owner): "ALPHA"}
    due = owner.due([p], found, sym)
    owner.apply_actions([d for d in due if d.kind == "DIVIDEND"], found, sym, "one")
    assert [t.amount for t in owner.txns(p) if t.kind == "DIVIDEND"] == [100]


def test_what_stands_already_is_known(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=100)
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 7, 1), amount=200)         # on the ex-date
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 9, 20), amount=300)        # when it was paid
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 12, 2), amount=90)
    found = [act("DIVIDEND", "2024-07-01", 2), act("DIVIDEND", "2024-09-02", 3), act("DIVIDEND", "2024-12-02", 1), act("DIVIDEND", "2024-11-01", 1),
             act("RIGHTS", "2024-10-01", 0)]
    assert [(d.day.month, d.state) for d in owner.due([p], found, {aid(owner): "ALPHA"})] == [
        (7, "here"), (9, "here"), (10, "hand"), (11, "new"), (12, "differs")]


def test_the_same_dividend_twice_is_not_taken_for_one(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=100)
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 8, 1), amount=100)
    due = owner.due([p], [act("DIVIDEND", "2024-06-03", 1), act("DIVIDEND", "2024-08-01", 1)], {aid(owner): "ALPHA"})
    assert [(d.day.month, d.state) for d in due] == [(6, "new"), (8, "here")]


def test_two_dividends_on_one_day(owner, two):  # noqa: F811
    _, p1, _, p2 = two
    for p in (p1, p2):
        buy(owner, p, qty=100)
    found, sym = [act("DIVIDEND", "2024-07-01", 6), act("DIVIDEND", "2024-07-01", 24)], {aid(owner): "ALPHA"}
    assert [d.state for d in owner.due([p1], found, sym)] == ["new", "new"]
    owner.add(p1, "DIVIDEND", "Alpha", date(2024, 7, 1), amount=3000)       # both as one
    owner.add(p2, "DIVIDEND", "Alpha", date(2024, 7, 1), amount=2400)       # the second alone
    assert [d.state for d in owner.due([p1], found, sym)] == ["here", "here"]
    assert [(d.amount, d.state) for d in owner.due([p2], found, sym)] == [(600, "new"), (2400, "here")]


def test_tax_once_the_limit_was_passed_before():
    rule = corporate.Deduction()
    assert rule.on(date(2024, 9, 2), D(8000), D(1000), D(0)) == 100
    assert rule.on(date(2024, 9, 2), D(4000), D(4000), D(0)) == 800


def test_a_demerger_by_hand_for_all_who_held(owner, two):  # noqa: F811
    _, p1, _, p2 = two
    buy(owner, p1, qty=100)
    buy(owner, p2, qty=5)
    found = [act("DEMERGER", "2024-07-01", "0.25", "1:4", other="Alpha New", kept=D("0.8"))]
    sym = {aid(owner): "ALPHA"}
    due = owner.due([p1, p2], found, sym)
    assert [(d.qty, d.state) for d in due] == [(25, "new"), (1, "new")]
    owner.apply_actions(due, found, sym, "demerger")
    new = aid(owner, "Alpha New")
    assert owner.book(p1).held(new) == (25, 2000) and owner.book(p1).held(aid(owner)) == (100, 8000) and owner.book(p2).held(new) == (1, 100)


def test_tax_on_dividends(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=1000, day=date(2019, 1, 1))
    sym = {aid(owner): "ALPHA"}
    found = [act("DIVIDEND", "2020-03-02", 50), act("DIVIDEND", "2020-07-01", 6), act("DIVIDEND", "2024-05-02", 4), act("DIVIDEND", "2024-08-01", 4),
             act("DIVIDEND", "2025-05-02", 9), act("DIVIDEND", "2025-08-01", 2)]
    assert {d.tds for d in owner.due([p], found, sym)} == {0}
    owner.set_tds(p, True)
    assert [d.tds for d in owner.due([p], found, sym)] == [0, 450, 0, 800, 0, 1100]
    owner.set_tds(p, True, "20", "1000")
    assert [d.tds for d in owner.due([p], found, sym)][2:4] == [800, 800]
    owner.apply_actions(owner.due([p], found, sym), found, sym, "x")
    assert sum(t.tds for t in owner.txns(p)) > 0
    r = build("Income summary", owner, ("portfolio", p), date(2024, 4, 1), date(2025, 3, 31), [])
    assert r.rows[-1] == ["Total", "", 8000, 1600, 6400]


def test_the_yearly_limit_is_one_for_a_person(owner, two):  # noqa: F811
    one = two[0]
    a, b, c = (owner.save_portfolio(one, n, entity=e) for n, e in (("A", "First"), ("B", "First"), ("C", "Second")))
    for p in (a, b, c):
        buy(owner, p, qty=1000)
        owner.set_tds(p, True)
    sym, found = {aid(owner): "ALPHA"}, [act("DIVIDEND", "2024-06-03", 2), act("DIVIDEND", "2024-09-02", 4), act("DIVIDEND", "2024-12-02", 1)]
    got = {(d.portfolio, d.day.month): d.tds for d in owner.due([a, b, c], found, sym)}
    assert [got[a, m] for m in (6, 9, 12)] == [got[b, m] for m in (6, 9, 12)] == [0, 600, 100]     # 4,000, then 12,000 in all
    assert [got[c, m] for m in (6, 9, 12)] == [0, 600, 100]
    owner.apply_actions(owner.due([a], found[:1], sym), found[:1], sym, "one")
    assert {d.day.month: d.tds for d in owner.due([b], found[1:2], sym)} == {9: 600}               # 2,000 in the other account, 4,000 here
    three = [act("DIVIDEND", "2025-06-03", 4)]
    assert [d.tds for d in owner.due([a, b], three, sym)] == [0, 0]
    assert [d.tds for d in owner.due([a, b], [act("DIVIDEND", "2025-06-03", 6)], sym)] == [600, 600]


def test_undoing_a_file_takes_the_actions_that_stood_on_it(owner, two):  # noqa: F811
    p = two[1]
    iid = owner.import_rows(p, [Row(1, date(2024, 1, 1), "BUY", "Alpha", D(100), D(10), D(1000))], "f", "x")
    buy(owner, p, asset="Beta", qty=10)
    sym = {aid(owner): "ALPHA", aid(owner, "Beta"): "BETA"}
    found = [act("BONUS", "2024-06-03", 1, "1:1"), act("DIVIDEND", "2024-07-01", 1), Action("BETA", date(2024, 7, 1), "DIVIDEND", D(1), "", "")]
    owner.apply_actions(owner.due([p], found, sym), found, sym, "x")
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 9, 1), amount=5)           # typed by a person: theirs to keep
    assert owner.undo_import(iid) == 3
    assert [(t.kind, t.amount) for t in owner.txns(p)] == [("BUY", 1000), ("DIVIDEND", 10), ("DIVIDEND", 5)]


def test_undoing_a_demerger_takes_its_new_share(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=100)
    found, sym = [act("DEMERGER", "2024-07-01", 1, "1:1", other="Alpha New", kept=D("0.8"))], {aid(owner): "ALPHA"}
    tid = owner.apply_actions(owner.due([p], found, sym), found, sym, "x")
    owner.undo_task(tid)
    assert "Alpha New" not in {a["name"] for a in owner.assets().values()} and owner.book(p).held(aid(owner)) == (100, 10000)


def test_the_price_of_2018_is_not_today_s(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=10)
    owner.set_price(aid(owner), date(2018, 1, 31), 7)
    assert owner.holdings(("portfolio", p), {})[0].source == "cost"
    owner.set_price(aid(owner), date(2024, 5, 1), 9)
    assert owner.holdings(("portfolio", p), {})[0].price == 9


def test_joining_keeps_how_a_share_is_taxed(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, asset="Alpha")
    buy(owner, p, asset="Alpha Ltd")
    owner.set_tax(aid(owner), "OTHER")
    owner.join_assets(aid(owner), aid(owner, "Alpha Ltd"))
    assert next(iter(owner.assets().values()))["tax"] == "OTHER"


def test_rights_over_tasks(rec, owner, two):  # noqa: F811
    one, p1, _, p2 = two
    buy(owner, p1, qty=10)
    buy(owner, p2, qty=10)
    found, sym = [act("DIVIDEND", "2024-07-01", 1)], {aid(owner): "ALPHA"}
    due = owner.due([p1, p2], found, sym)
    tid = owner.apply_actions(due, found, sym, "both")
    u = member(rec, owner, [{"family_id": one, "can_write": 1}])
    with pytest.raises(AccessError):
        u.due([p2], found, sym)
    with pytest.raises(AccessError):
        u.apply_actions(due, found, sym, "x")
    with pytest.raises(AccessError):
        u.undo_task(tid)
    reader = member(rec, owner, [{"family_id": one, "can_read": 1}], "reader@example.com")
    with pytest.raises(AccessError):
        reader.apply_actions([d for d in due if d.portfolio == p1], found, sym, "x")
    owner.lock_portfolio(p1, True)
    with pytest.raises(EntryError):
        owner.undo_task(tid)


def test_tds_cannot_exceed_what_was_paid(owner, two):  # noqa: F811
    with pytest.raises(EntryError):
        owner.add(two[1], "DIVIDEND", "Alpha", date(2024, 1, 1), amount=100, tds=101)
    with pytest.raises(EntryError):
        owner.add(two[1], "BONUS", "Alpha", date(2024, 1, 1), qty=1, tds=1)


# ── the reports ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_report_is_made_and_saved(owner, two):  # noqa: F811
    p = two[1]
    owner.add_note(p, date(2016, 5, 2), [dict(side="BUY", asset="Alpha", qty=100, price=100)])
    owner.add_note(p, date(2024, 1, 2), [dict(side="BUY", asset="Alpha", qty=100, price=200)])
    owner.add_note(p, date(2024, 5, 2), [dict(side="BUY", asset="Beta", qty=10, price=10), dict(side="SELL", asset="Beta", qty=10, price=12)])
    owner.add_note(p, date(2024, 6, 3), [dict(side="SELL", asset="Alpha", qty=150, price=300)])
    owner.add_note(p, date(2025, 3, 20), [dict(side="SELL", asset="Alpha", qty=20, price=300)])
    owner.add_note(p, date(2023, 6, 1), [dict(side="BUY", asset="Alpha Gold ETF", qty=10, price=50)])
    owner.add_note(p, date(2024, 9, 2), [dict(side="SELL", asset="Alpha Gold ETF", qty=10, price=70)])
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 9, 2), amount=500, tds=50)
    at, days = ("portfolio", p), (date(2024, 4, 1), date(2025, 3, 31))
    held = owner.holdings(at, {}, days[1])
    names = owner.assets()
    how = Choice(lambda a: tax.class_of(names[a]["name"]), lambda a: D(150))
    got = {k: build(k, owner, at, *days, held, how) for k in KINDS_OF.keys() - EARNED}
    for k, r in got.items():
        assert all(len(row) == len(r.head) == len(r.places) for row in r.rows), k
        assert excel(r.title, ["x"], {}, (r.head, r.rows), ["0"] * len(r.head), r.total, r.strong)[:2] == b"PK"
        assert pdf(r.title, ["x"], {}, (r.head, r.rows), r.places, r.total, r.strong)[:4] == b"%PDF"
    itr = got["Capital gains, ITR format"]
    assert [r[0] for i, r in enumerate(itr.rows) if i in itr.strong] == ["Intraday profit or loss", "Total, intraday", "Short term capital gain", "Total, short term",
                                                                       "Long term capital gain", "Total, long term"]
    assert itr.rows[-1][-1] == 20 + 100 * 150 + 50 * 100 + 20 * 100
    assert got["Capital gains summary"].rows[-1][-1] == itr.rows[-1][-1]
    form = got["Schedule 112A"].rows
    assert [(r[1], r[2], r[3], r[14]) for r in form[:-1]] == [("BE", "BE", "", 15000), ("AE", "AE", "INNOTREQUIRD", 2000)]
    assert len(got["ClearTax format"].rows) == len(got["Winman format"].rows) == 3
    how.equity = False
    assert build("Capital gains, ITR format", owner, at, *days, held, how).rows[-1][-1] == 200
    assert got["Profit and loss summary"].rows[-1][2] == 500


def test_an_excel_file_has_its_formats():
    ws = openpyxl.load_workbook(io.BytesIO(excel("T", ["x"], {}, (["Name", "Day", "Sum"], [["Part", None, None], ["A", date(2025, 1, 2), D("1.5")], ["Total", None, D(2)]]),
                                                 ["@", "#,##0.00", "#,##0.00"], True, {0}))).active
    a, b, c = list(ws.iter_rows())[-3:]
    assert a[0].font.bold and not b[0].font.bold and c[0].font.bold
    assert (b[1].number_format, b[2].number_format) == ("DD/MM/YYYY", "#,##0.00")


def test_a_trading_portfolio_has_no_capital_gains(owner, two):  # noqa: F811
    one = two[0]
    p = owner.save_portfolio(one, "Desk", trading=True)
    buy(owner, p, qty=10, price=100)
    buy(owner, p, qty=4, price=150, day=date(2024, 5, 2), side="SELL")
    at, days = ("portfolio", p), (date(2024, 4, 1), date(2025, 3, 31))
    assert not build("Capital gains, ITR format", owner, at, *days, []).rows
    held = owner.holdings(at, {}, days[1])
    held[0].price = D(80)
    assert build("Stock in trade", owner, at, *days, held).rows[-1][2:] == [600, 480, 480]


def test_unrealised_says_when_it_turns_long(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=10, price=100, day=date(2024, 3, 1))
    buy(owner, p, qty=10, price=100, day=date(2024, 9, 2))
    held = owner.holdings(("portfolio", p), {}, date(2025, 3, 31))
    held[0].price = D(130)
    r = build("Unrealised capital gains", owner, ("portfolio", p), date(2024, 4, 1), date(2025, 3, 31), held)
    assert [(x[1], x[6], x[7]) for x in r.rows[:2]] == [("Short term", 300, date(2025, 9, 3)), ("Long term", 300, None)]


def test_a_sale_s_loss_joins_only_the_bonus_shares_kept():
    txns = [Txn(1, date(2023, 7, 28), "BUY", 1, D(1), D(0), D(754)), Txn(2, date(2023, 8, 7), "BONUS", 1, D(2)),
            Txn(3, date(2023, 10, 6), "SELL", 1, D(2), D(0), D(705)), Txn(4, date(2024, 1, 5), "SELL", 1, D(1), D(0), D(500))]
    got = tax.gains(txns, engine.run(txns), lambda a: "EQUITY", lambda a: None)
    assert [g.gain for g in got] == [0, D("352.5"), D("98.5")]


def test_actions_close_together_are_each_counted(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=100)
    sym = {aid(owner): "ALPHA"}
    found = [act("BONUS", "2024-06-03", 1, "1:1"), act("BONUS", "2024-07-15", 1, "1:1 again"), act("SPLIT", "2024-08-01", 2), act("SPLIT", "2024-09-01", 5)]
    got = owner.due([p], found, sym)
    assert [(d.kind, d.state, d.qty) for d in got] == [("BONUS", "new", 100), ("BONUS", "new", 200), ("SPLIT", "new", 0), ("SPLIT", "new", 0)]
    owner.apply_actions(got, found, sym, "x")
    assert owner.book(p).held(aid(owner))[0] == 4000 and {d.state for d in owner.due([p], found, sym)} == {"here"}


def test_a_split_entered_with_another_ratio_differs(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, qty=100)
    owner.add(p, "SPLIT", "Alpha", date(2024, 6, 3), ratio=2)
    assert [d.state for d in owner.due([p], [act("SPLIT", "2024-06-03", 5)], {aid(owner): "ALPHA"})] == ["differs"]


@pytest.mark.parametrize("day", [date(9999, 12, 31), date(1, 1, 1)])
def test_a_file_with_a_date_that_cannot_be_is_refused(owner, two, day):  # noqa: F811
    rows = [Row(2, date(2024, 1, 1), "BUY", "Alpha", D(1), D(1), D(1)), Row(3, day, "BUY", "Alpha", D(1), D(1), D(1))]
    for work in (lambda: owner.plan(two[1], rows), lambda: owner.import_rows(two[1], rows, "f", "x")):
        with pytest.raises(EntryError, match="Line 3"):
            work()
    assert not owner.txns(two[1])
