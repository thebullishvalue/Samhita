"""Returns of any period against figures worked out by hand; strategies, advisers, benchmarks, saved reports."""

import sys
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import engine, performance as pf  # noqa: E402
from core.access import AccessError  # noqa: E402
from core.engine import Txn  # noqa: E402
from core.indices import Index, tidy  # noqa: E402
from core.ledger import EntryError  # noqa: E402
from core.strategy import part  # noqa: E402
from test_ledger import buy, member, owner, rec, two  # noqa: E402, F401


def aid(desk, name="Alpha"):
    return next(k for k, a in desk.assets().items() if a["name"] == name)


def told(desk, at, prices, **kw):
    """``prices``: share → [(from this day, price)]."""
    def on(name, day):
        return next((p for d, p in reversed(prices.get(name, [])) if d <= day), None)

    def held(day):
        q = {f"name:{n}": (on(n, day), float("nan")) for n in prices if on(n, day)}
        return desk.holdings(at, q, day)
    names = {k: a["name"] for k, a in desk.assets().items()}
    return pf.Told(held, lambda a, d: (lambda p: None if p is None else D(str(p)))(on(names[a], d)), lambda a: "Shares", **kw)


def test_mprofits_total_gain(owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, day=date(2024, 1, 1), qty=1000, price=100)
    owner.add_note(p, date(2024, 6, 3), [dict(side="SELL", asset="Alpha", qty=400, price=100)])
    owner.add(p, "DIVIDEND", "Alpha", date(2024, 7, 1), amount=10000)
    t = told(owner, ("portfolio", p), {"Alpha": [(date(2024, 1, 1), 125)]})
    x = pf.together(pf.whole(owner, ("portfolio", p), date(2024, 1, 1), date(2024, 9, 30), t), date(2024, 1, 1), date(2024, 9, 30))
    assert (x.inflow, x.outflow, x.income, x.closing, x.gain, x.percent) == (100000, 40000, 10000, 75000, 25000, 25.0)
    assert x.rate() == (25.0, "Absolute") and x.rate(True)[1] == "XIRR"


def test_a_period_opens_at_the_market(owner, two):  # noqa: F811
    p, at = two[1], ("portfolio", two[1])
    buy(owner, p, day=date(2020, 1, 1), qty=10, price=100)
    t = told(owner, at, {"Alpha": [(date(2020, 1, 1), 100), (date(2023, 1, 1), 200), (date(2024, 3, 31), 300)]})
    x = pf.together(pf.whole(owner, at, date(2023, 4, 1), date(2024, 3, 31), t), date(2023, 4, 1), date(2024, 3, 31))
    assert (x.opening, x.closing, x.gain, x.percent) == (2000, 3000, 1000, 50.0) and x.start == date(2023, 3, 31)
    assert x.rate()[1] == "XIRR" and x.rate()[0] == pytest.approx((1.5 ** (365 / 366) - 1) * 100, abs=1e-6)


def test_all_to_date_agrees_with_the_working_screen(owner, two):  # noqa: F811
    p, at = two[1], ("portfolio", two[1])
    buy(owner, p, day=date(2021, 1, 1), qty=100, price=10)
    buy(owner, p, asset="Beta", day=date(2021, 5, 1), qty=10, price=50)
    owner.add(p, "DEMERGER", "Alpha", date(2022, 1, 3), other="Gamma", other_qty=20, kept=D("80"))
    owner.add_note(p, date(2022, 6, 1), [dict(side="SELL", asset="Beta", qty=30, price=60)])        # twenty of them never bought
    end = date(2024, 1, 1)
    t = told(owner, at, {"Alpha": [(date(2021, 1, 1), 15)], "Gamma": [(date(2022, 1, 3), 11)]})
    x = pf.together(pf.whole(owner, at, date(2021, 1, 1), end, t), date(2021, 1, 1), end)
    old = owner.returns(at, sum(h.value for h in t.held(end)), end)
    assert x.xirr == pytest.approx(old["xirr"] * 100) and x.gain == old["gain"] and x.inflow == old["in"] - 1200 and x.outflow == 600


def test_moves_inside_are_no_money(owner, two):  # noqa: F811
    p = two[1]
    q = owner.save_portfolio(two[0], "Second", entity="E1")
    buy(owner, p, day=date(2020, 1, 1), qty=10, price=100)
    owner.add(p, "TRANSFER_OUT", "Alpha", date(2023, 6, 1), qty=10, to=q)
    at = ("family", two[0])
    t = told(owner, at, {"Alpha": [(date(2020, 1, 1), 100), (date(2023, 1, 1), 200), (date(2023, 6, 1), 250), (date(2023, 12, 1), 300)]})
    days = date(2023, 4, 1), date(2024, 3, 31)
    some = pf.whole(owner, at, *days, t)
    x = pf.together(some, *days)
    assert (x.opening, x.inflow, x.outflow, x.closing, x.gain) == (2000, 0, 0, 3000, 1000)
    by = {n: pf.together(v, *days) for n, v in pf.gather(owner, some, "Portfolio", t.kind).items()}
    assert (by["P1"].outflow, by["P1"].gain, by["Second"].inflow, by["Second"].gain) == (2500, 500, 2500, 500)      # at the market of that day


def test_a_merger_inside_a_period_is_at_the_market(owner, two):  # noqa: F811
    p, at = two[1], ("portfolio", two[1])
    buy(owner, p, day=date(2020, 1, 1), qty=10, price=100)
    owner.add(p, "MERGER", "Alpha", date(2023, 7, 3), other="Omega", other_qty=5)
    t = told(owner, at, {"Alpha": [(date(2020, 1, 1), 200)], "Omega": [(date(2023, 7, 3), 440), (date(2024, 3, 1), 500)]})
    days = date(2023, 4, 1), date(2024, 3, 31)
    by = {n: pf.together(v, *days) for n, v in pf.gather(owner, pf.whole(owner, at, *days, t), "Share", t.kind).items()}
    assert (by["Alpha"].opening, by["Alpha"].outflow, by["Alpha"].gain) == (2000, 2200, 200) and (by["Omega"].inflow, by["Omega"].gain) == (2200, 300)


def flat(*levels):
    return Index([d for d, _ in levels], [float(v) for _, v in levels])


def test_the_same_money_in_an_index():
    index = flat((date(2022, 12, 30), 100), (date(2023, 7, 3), 200), (date(2023, 12, 29), 400))
    line = pf.Line(date(2023, 1, 1), date(2022, 12, 31), date(2023, 12, 31), D(1000), D(1000), D(500), D(0), D(9), D(0), D(0),
                   [(date(2022, 12, 31), D(-1000)), (date(2023, 7, 3), D(-1000)), (date(2023, 7, 4), D(500))])
    m = pf.Measure("I", ((index, 1.0),))
    index.days.insert(2, date(2023, 7, 4)); index.close.insert(2, 250.0)            # noqa: E702
    other = pf.same_money(line, m)
    assert other.closing == D("5200")                   # 10 + 5 - 2 units at 400
    assert pf.growth(m, date(2023, 1, 1), date(2023, 12, 31)) == (pytest.approx(300), True)
    half = pf.Measure("B", ((index, 0.5), (flat((date(2022, 12, 30), 10), (date(2023, 12, 29), 10)), 0.5)))
    assert pf.growth(half, date(2023, 1, 1), date(2023, 12, 31))[0] == pytest.approx(150)
    assert pf.growth(m, date(2020, 1, 1), date(2023, 12, 31)) is None and pf.same_money(line, pf.Measure("L", ((flat((date(2023, 6, 1), 1)), 1.0),))) is None


def test_a_bad_close_is_dropped():
    d = date(2024, 1, 1)
    rows = [(d + timedelta(days=i), v) for i, v in enumerate((100, 101, 10, 102, 60, 61, float("nan")))]
    assert tidy(rows).close == [100, 101, 102, 60, 61]          # a fall that stays is real


@pytest.mark.parametrize("kind", pf.SPANS)
def test_periods_follow_each_other(kind):
    got = pf.spans(kind, date(2019, 6, 11), date(2026, 12, 26))
    assert got[-1][2] == date(2026, 12, 26) and len(got) <= 12 and all(a <= b for _, a, b in got)
    if kind != pf.SPANS[0]:
        assert all(a[2] + timedelta(days=1) == b[1] for a, b in zip(got, got[1:]))
    if "financial" in kind:
        assert got[0] == ("2019-20", date(2019, 6, 11), date(2020, 3, 31)) and got[-1][0] == "2026-27"


def test_every_report_adds_up(owner, two):  # noqa: F811
    from core.statements import EARNED
    p, at = two[1], ("family", two[0])
    q = owner.save_portfolio(two[0], "Second")
    buy(owner, p, day=date(2020, 1, 1), qty=10, price=100)
    buy(owner, q, day=date(2021, 1, 1), qty=10, price=150)
    buy(owner, q, asset="Beta", day=date(2023, 1, 2), qty=5, price=10)
    index = flat((date(2019, 12, 31), 100), (date(2022, 1, 5), 130), (date(2024, 3, 28), 160))
    index = Index([date(2019, 12, 31) + timedelta(days=i) for i in range(1600)], [100 + i / 20 for i in range(1600)])
    prices = {"Alpha": [(date(2020, 1, 1), 100), (date(2023, 1, 1), 200)], "Beta": [(date(2023, 1, 2), 20)]}
    end = date(2024, 3, 31)
    periods = pf.spans(pf.SPANS[3], date(2020, 1, 1), end)
    for by in pf.BY:
        t = told(owner, at, prices, by=by, split=True, measure=pf.Measure("Nifty", ((index, 1.0),)))
        reports = [pf.review(owner, at, date(2023, 4, 1), end, t), pf.snapshot(owner, at, date(2023, 4, 1), end, t), pf.many(owner, at, periods, t),
                   pf.many_detailed(owner, at, periods, t), pf.yearly_returns(owner, at, end, t, True)]
        assert {r.title for r in reports} == EARNED
        for r in reports:
            assert r.rows and all(len(x) == len(r.head) == len(r.places) for x in r.rows) and r.signed <= set(r.head)
        snap = reports[1].rows
        for i in (1, 2, 3, 4, 5, 6):
            assert sum(x[i] for x in snap[:-1]) == snap[-1][i]
        assert snap[-1][5] == 4100


# ── strategies ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_what_happens_to_shares_follows_them():
    d = date
    txns = [Txn(1, d(2020, 1, 1), "BUY", 1, D(100), D(0), D(1000)), Txn(2, d(2020, 2, 1), "BUY", 1, D(300), D(0), D(6000)),
            Txn(3, d(2020, 3, 1), "BONUS", 1, D(400)), Txn(4, d(2020, 4, 1), "SPLIT", 1, ratio=D(2)), Txn(5, d(2020, 5, 1), "DIVIDEND", 1, amount=D(1600), tds=D(160)),
            Txn(6, d(2020, 6, 1), "DEMERGER", 1, amount=D(5600)), Txn(7, d(2020, 6, 1), "DEMERGER_IN", 2, D(160), D(0), D(1400), link=1),
            Txn(8, d(2020, 7, 1), "SELL", 1, D(1600), D(0), D(8000)), Txn(9, d(2020, 7, 20), "DIVIDEND", 1, amount=D(800))]
    whole = part(txns, {1: None, 2: None, 8: None})
    assert whole == [t if t.id != 6 else whole[5] for t in txns] and engine.run(whole).holdings() == engine.run(txns).holdings()
    got = part(txns, {1: None, 8: D(400)})
    by = {t.id: t for t in got}
    assert (by[3].qty, by[5].amount, by[5].tds, by[7].qty) == (100, 400, 40, 40)
    book = engine.run(got)
    assert book.held(1) == (0, 0) and book.held(2) == (40, 200) and book.matches[0].proceeds + book.matches[1].proceeds == 2000
    assert by[9].amount == 200                          # paid after the shares had gone
    assert part(txns, {}) == []


def test_a_strategy_is_seen_as_a_portfolio(rec, owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p, day=date(2023, 1, 2), qty=100, price=10)
    buy(owner, p, asset="Beta", day=date(2023, 1, 2), qty=50, price=10)
    owner.add(p, "DIVIDEND", "Alpha", date(2023, 6, 1), amount=100)
    s = owner.save_strategy(two[0], "Long haul", goal=True)
    lines = {r["asset"]: r["id"] for r in owner.assignable(p)}
    assert set(lines) == {"Alpha", "Beta"}
    owner.assign(s, [lines["Alpha"]], "40")
    at = ("strategy", s)
    (h,) = owner.holdings(at, {"name:Alpha": (12.0, 11.0)})
    assert (h.qty, h.cost, h.value, h.today) == (40, 400, 480, 40) and owner.returns(at, h.value)["income"] == 40
    got = owner.register(at)
    assert [(r["kind"], r["qty"], r["amount"]) for r in got] == [("DIVIDEND", "0", "40"), ("BUY", "40", "400")] and not owner.can(got[0]["portfolio_id"], "write")
    assert owner.register(at, lines["Beta"]) == []
    for bad in ("0", "101", "x", "nan"):
        with pytest.raises(EntryError):
            owner.assign(s, [lines["Alpha"]], bad)
    with pytest.raises(EntryError):
        owner.assign(s, [next(r["id"] for r in owner.register(("portfolio", p)) if r["kind"] == "DIVIDEND")])
    buy(owner, two[3])
    with pytest.raises(EntryError):
        owner.assign(s, [owner.txns(two[3])[0].id])     # of another family
    owner.assign(s, [lines["Alpha"], lines["Beta"]])
    assert [x.qty for x in owner.holdings(at, {})] == [100, 50] and owner.holdings(("portfolio", p), {})[0].qty == 100
    owner.delete([lines["Beta"]])
    assert owner.unassign(s, [lines["Alpha"]]) == 1 and owner.members(at) == []
    u = member(rec, owner, [{"portfolio_id": p, "can_read": 1, "can_write": 1}])
    assert u.strategies(two[0]) == []
    for work in (lambda: u.members(at), lambda: u.assign(s, [lines["Alpha"]]), lambda: u.delete_strategy(s), lambda: u.save_strategy(two[0], "X")):
        with pytest.raises((AccessError, EntryError)):
            work()
    owner.delete_strategy(s)
    assert owner.strategies(two[0]) == []


def test_advisers(rec, owner, two):  # noqa: F811
    p = two[1]
    buy(owner, p)
    buy(owner, p, asset="Beta")
    a, b = owner.save_adviser("Ann", "a@example.com"), owner.save_adviser("Bob")
    owner.tag(p, [], a)
    owner.tag(p, [aid(owner, "Beta")], b)
    assert [owner.adviser_of(p, aid(owner, n)) for n in ("Alpha", "Beta")] == ["Ann", "Bob"] and owner.adviser_of(two[3], aid(owner)) == "No adviser"
    u = member(rec, owner, [{"portfolio_id": two[3], "can_read": 1}])
    assert u.advisers() == [] and u.adviser_of(two[3], aid(owner)) == "No adviser"
    with pytest.raises(AccessError):
        u.tag(p, [], a)
    with pytest.raises(AccessError):
        u.save_adviser("Eve")
    owner.tag(p, [aid(owner, "Beta")], None)
    assert owner.adviser_of(p, aid(owner, "Beta")) == "Ann"
    owner.join_assets(aid(owner), aid(owner, "Beta"))
    owner.delete_adviser(a)
    assert owner.advised() == {}


def test_benchmarks_go_from_the_nearest(rec, owner, two):  # noqa: F811
    fam, p = two[0], two[1]
    g = owner.save_group(fam, "G", [p])
    assert owner.benchmark(("portfolio", p), fam) == "^NSEI"
    with pytest.raises(EntryError):
        owner.save_blend("Half", {"^NSEI": 50, "GOLDBEES.NS": 40})
    with pytest.raises(EntryError):
        owner.save_blend("One", {"^NSEI": 100})
    b = owner.save_blend("Half", {"^NSEI": 50, "GOLDBEES.NS": "50"})
    for kind, place, what in (("all", 0, "^BSESN"), ("family", fam, "^CRSLDX"), ("group", g, f"blend:{b}")):
        owner.set_benchmark(kind, place, what)
        assert owner.benchmark(("portfolio", p), fam) == what
    owner.set_benchmark("portfolio", p, "^CNXIT")
    assert owner.benchmark(("portfolio", p), fam) == "^CNXIT" and owner.benchmark(("group", g), fam) == f"blend:{b}"
    assert owner.weights(f"blend:{b}") == {"^NSEI": 50, "GOLDBEES.NS": 50}
    owner.set_benchmark("portfolio", p, "")
    owner.delete_blend(b)
    assert owner.benchmark(("portfolio", p), fam) == "^CRSLDX"
    u = member(rec, owner, [{"portfolio_id": p, "can_read": 1}])
    for kind, place in (("all", 0), ("family", fam), ("group", g), ("portfolio", p)):
        with pytest.raises(AccessError):
            u.set_benchmark(kind, place, "^NSEI")
    with pytest.raises(EntryError):
        owner.set_benchmark("all", 0, "nonsense")


def test_saved_settings_and_the_report_log(rec, owner, two):  # noqa: F811
    u = member(rec, owner, [{"portfolio_id": two[1], "can_read": 1}])
    owner.save_choices("Transactions", "Mine", {"a": 1})
    owner.save_choices("Transactions", "mine", {"a": 2})
    assert [s["choices"] for s in owner.saved("Transactions")] == [{"a": 2}] and u.saved("Transactions") == []
    u.forget_choices(owner.saved("Transactions")[0]["id"])
    assert len(owner.saved("Transactions")) == 1
    n = len(rec.store.files)
    for i in range(205):
        owner.note_made(f"t{i}", "Transactions", "P1", "all", {})
    assert len(rec.store.files) == n and owner.made()[0]["at"] == "t204" and u.made() == []
    owner.add_family("Third")
    assert not rec.waiting and len(owner.made()) == 200 and owner.made()[0]["at"] == "t204"


def test_a_pdf_breaks_no_figure():
    from reportlab.pdfbase.pdfmetrics import stringWidth

    from core.reports import _fit, pdf
    head = ["Share", "Kind", "Bought"] + [f"Amount {i}" for i in range(17)]
    rows = [["A rather long name of a company", "Gold, silver and overseas funds", date(2024, 1, 1)] + [D("12345678")] * 17]
    size, widths = _fit(head, rows, [0] * 20, 1122)
    assert sum(widths) == pytest.approx(1122) and all(w > stringWidth("1,23,45,678", "Helvetica-Bold", size) + 12 for w in widths[3:])
    assert pdf("T", ["a"], {}, (head, rows), [0] * 20).startswith(b"%PDF")


def test_one_zip_for_every_portfolio(owner, two):  # noqa: F811
    import io
    import zipfile

    from views import reports
    buy(owner, two[1])
    q = owner.save_portfolio(two[0], "Second/one")
    owner.save_portfolio(two[0], "Empty")
    buy(owner, q)
    made, n = reports._batch(owner, ("family", two[0]), "Transactions", reports.Asked(date(2000, 1, 1), date(2026, 1, 1)), {}, "")
    names = zipfile.ZipFile(io.BytesIO(made)).namelist()
    assert n == 2 and names == [f"{x}/Transactions.{k}" for x in (f"P1 {two[1]}", f"Second one {q}") for k in ("xlsx", "pdf")]


def test_a_transfer_between_portfolios_stays_in_the_strategy(owner, two):  # noqa: F811
    p, q = two[1], owner.save_portfolio(two[0], "Second")
    buy(owner, p, day=date(2023, 1, 2), qty=10, price=10)
    owner.add(p, "TRANSFER_OUT", "Alpha", date(2023, 6, 1), qty=5, to=q)
    bought, out = ([r["id"] for r in owner.assignable(p) if (r["kind"] == "BUY") == b] for b in (True, False))
    came = [r["id"] for r in owner.assignable(q)]
    prices = {"Alpha": [(date(2023, 1, 1), 10), (date(2023, 6, 1), 20), (date(2024, 1, 1), 30)]}

    def told_of(name, tids):
        sid = owner.save_strategy(two[0], name)
        owner.assign(sid, tids)
        at, a, z = ("strategy", sid), date(2023, 1, 2), date(2024, 3, 1)
        x = pf.together(pf.whole(owner, at, a, z, told(owner, at, prices)), a, z)
        return sid, sum(h.qty for h in owner.holdings(at, {})), x.inflow, x.gain, len(owner.unmatched(at))
    sid, *got = told_of("Both", bought + out)
    assert got == [10, 100, 200, 0]                     # one half is given: the other follows it
    assert told_of("What came", came)[1:] == (5, 50, 100, 0)       # never its own before: what it cost is money put in
    owner.unassign(sid, came)
    assert set(owner.assigned(sid)) == set(bought)


def test_a_strategys_part_is_never_more_than_the_whole(owner, two):  # noqa: F811
    buy(owner, two[1], day=date(2023, 1, 2), qty=10, price=10)
    tid = owner.assignable(two[1])[0]["id"]
    sid = owner.save_strategy(two[0], "S")
    owner.assign(sid, [tid], 8)
    owner.edit(tid, day=date(2023, 1, 2), qty=9, price=10, amount=90)
    assert owner.assigned(sid) == {tid: "8"}
    owner.edit(tid, day=date(2023, 1, 2), qty=6, price=10, amount=60)
    assert owner.assigned(sid) == {tid: ""}


def test_one_portfolio_of_a_strategy_shows_its_own_quantities(owner, two):  # noqa: F811
    buy(owner, two[1], day=date(2023, 1, 2), qty=10, price=10)
    sid = owner.save_strategy(two[0], "S")
    owner.assign(sid, [owner.assignable(two[1])[0]["id"]], 4)
    code = owner.members(("strategy", sid))[0]
    assert [r["qty"] for r in owner.register(("portfolio", code))] == ["4"]


def test_a_benchmark_goes_with_its_portfolio(owner, two):  # noqa: F811
    q = owner.save_portfolio(two[0], "Short lived")
    owner.set_benchmark("portfolio", q, "^BSESN")
    g = owner.save_group(two[0], "G", [two[1]])
    owner.set_benchmark("group", g, "^BSESN")
    owner.delete_portfolio(q)
    owner.delete_group(two[0], g)
    assert owner.benchmarks() == {}


def test_a_blend_needs_numbers_and_a_name_of_its_own(owner):  # noqa: F811
    for bad in ("nan", "inf", "a lot"):
        with pytest.raises(EntryError):
            owner.save_blend("B", {"^NSEI": bad, "^BSESN": 50})
    owner.save_blend("Nifty 50", {"^NSEI": 50, "^BSESN": 50})
    names = list(owner.measures().values())
    assert len(names) == len(set(names))
    with pytest.raises(EntryError):
        owner.save_adviser("No adviser")


def test_no_two_choices_read_the_same():
    from views.common import apart
    rows = [{"id": 1, "n": "Main", "f": "One"}, {"id": 2, "n": "Main", "f": "Two"}, {"id": 3, "n": "Other", "f": "Two"}]
    assert list(map(apart(rows, lambda r: r["n"], lambda r: r["f"]), rows)) == ["Main · One", "Main · Two", "Other"]
    assert list(map(apart(rows, lambda r: r["n"]), rows)) == ["Main (1)", "Main (2)", "Other"]


def _files(monkeypatch, files):
    """The exchange's files of some days: day → [(symbol, ISIN, close)]."""
    import pandas as pd

    from core import market
    from views import common, portfolio

    def last(d, *_):
        for back in range(8):
            if got := files.get(d - timedelta(days=back)):
                return d - timedelta(days=back), pd.DataFrame([(s, i, c, c) for s, i, c in got], columns=["SYMBOL", "ISIN", "CLOSE", "PREV"])
        return None, pd.DataFrame()
    monkeypatch.setattr(market, "last_session", last)
    monkeypatch.setattr(portfolio, "listed", lambda: pd.DataFrame(columns=["SYMBOL", "NAME", "ISIN", "INDEX"]))
    common._closes().clear()
    return common


def test_a_share_not_traded_that_day_has_its_last_close(monkeypatch, owner, two):  # noqa: F811
    p, at = two[1], ("portfolio", two[1])
    for name, symbol, isin in (("Alpha", "ALPHA", "INE111A01011"), ("Beta", "NEWBETA", "INE222A01029"), ("Gamma", "GAMMA", "INE333A01017")):
        buy(owner, p, asset=name, day=date(2023, 1, 2), qty=10, price=10)
        owner.set_symbols({aid(owner, name): (symbol, isin)})
    owner.add(p, "SPLIT", "Gamma", date(2023, 3, 31), ratio=5)
    common = _files(monkeypatch, {date(2023, 3, 30): [("ALPHA", "INE111A01011", 15.0), ("GAMMA", "INE333A01017", 50.0)],
                                  date(2023, 3, 31): [("BETA", "INE222A01011", 12.0)]})
    day = date(2023, 3, 31)
    t = common.teller(owner, at, {}, [day])
    got = {h.name: (h.price, h.source == "cost") for h in t.held(day)}
    assert got["Alpha"] == (15, False)                  # the day before's
    assert got["Beta"] == (12, False)                   # by its issuer: symbol and ISIN have both changed since
    assert got["Gamma"][1]                              # the day before's is from before the split
    assert not t.unread and common.unpriced(t, [day]) == ["Gamma"]


def test_what_stands_at_cost_today_gains_nothing_from_a_price_of_before(monkeypatch, owner, two):  # noqa: F811
    """A share with no symbol was known by its name on past days and not today: the difference was shown as its return."""
    p, at, day = two[1], ("portfolio", two[1]), date(2023, 3, 31)
    from core.ledger import today as now
    today = now()                                            # the app's day is India's, not this machine's
    buy(owner, p, asset="Alpha Industries Limited", day=date(2023, 1, 2), qty=10, price=10)
    common = _files(monkeypatch, {day: [("ALPHA", "INE111A01011", 15.0)]})
    import pandas as pd
    from views import portfolio
    monkeypatch.setattr(portfolio, "listed", lambda: pd.DataFrame([("ALPHA", "Alpha Industries Limited", "INE111A01011", "")], columns=["SYMBOL", "NAME", "ISIN", "INDEX"]))
    t = common.teller(owner, at, {}, [day, today])
    assert [(h.value, h.source) for h in t.held(day)] == [(100, "cost")] == [(h.value, h.source) for h in t.held(today)]
    past = common.teller(owner, at, {}, [day])              # a day by itself is told at its price
    assert past.held(day)[0].value == 150


def test_a_day_that_could_not_be_read_is_said(monkeypatch, owner, two):  # noqa: F811
    buy(owner, two[1], day=date(2023, 1, 2), qty=10, price=10)
    common = _files(monkeypatch, {})
    t = common.teller(owner, ("portfolio", two[1]), {}, [date(2023, 3, 31)])
    assert t.unread == [date(2023, 3, 31)] and common.unpriced(t, t.unread) == [] and common.unread(t.unread)[0]["kind"] == "warning"


def test_no_day_asked_for_is_dropped_from_the_kept_ones(monkeypatch):
    start = date(2020, 1, 1)
    common = _files(monkeypatch, {start + timedelta(days=i): [("A", "", 1.0)] for i in range(420)})
    common.closes([start + timedelta(days=i) for i in range(300)])
    wanted = [start, *(start + timedelta(days=i) for i in range(300, 400))]
    assert set(common.closes(wanted)) == set(wanted) and len(common._closes()) <= 300


def test_initials_are_one_word():
    from core.listing import key
    assert key("T.V.Today Network") == key("TV Today Network Limited") and key("A B C Tools") == "abc tools"


def test_a_demerged_share_is_bought_with_the_old_one(owner, two):  # noqa: F811
    """From the beginning, the part of the cost that went to the new share was paid when the old one was bought: in its lines and in the total."""
    p, at = two[1], ("portfolio", two[1])
    buy(owner, p, asset="Old", day=date(2023, 1, 2), qty=10, price=100)
    owner.add(p, "DEMERGER", "Old", date(2024, 1, 2), other="New", other_qty=10, kept=80)
    t = told(owner, at, {"Old": [(date(2023, 1, 2), 90)], "New": [(date(2023, 1, 2), 30)]})
    rows = {r[0]: r for r in pf.yearly_returns(owner, at, date(2025, 1, 1), t, True).rows}
    assert rows["Old"][3] == 800 and rows["Old"][4] == 0 and rows["New"][3] == 200
    assert rows["New"][8] == D(str(round(((300 / 200) ** (365 / 730) - 1) * 100, 2)))
    assert rows["Total"][3] == 1000 and rows["Total"][6] == rows["Old"][6] + rows["New"][6] == 200
