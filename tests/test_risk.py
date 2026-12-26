"""Today's holdings carried back: falls, months, splits the source has not allowed for. And the report library. Every name and figure is invented."""

import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import risk                                                       # noqa: E402
from core.statements import KINDS_OF, Report                                # noqa: E402
from views import common, frame, reports                                    # noqa: E402
from views import risk as page                                              # noqa: E402


def days(*values, start="2026-01-01"):
    return pd.Series([float(v) for v in values], index=pd.bdate_range(start, periods=len(values)))


def test_falls_are_told_from_the_peak_to_the_lowest_and_back():
    s = days(100, 110, 99, 88, 104, 110, 120, 114, 119)
    deep, late = risk.falls(s)
    assert (deep.peak, deep.low, deep.back) == (s.index[1], s.index[3], s.index[5]) and deep.depth == pytest.approx(-20)
    assert (late.peak, late.low, late.back) == (s.index[6], s.index[7], None) and late.depth == pytest.approx(-5)
    assert risk.falls(days(1, 2, 3)) == [] and len(risk.falls(s, 10)) == 1


def test_months_join_to_their_year():
    s = pd.Series([100.0, 110.0, 99.0, 108.9, 98.01], index=pd.to_datetime(["2025-11-14", "2025-11-28", "2025-12-31", "2026-01-30", "2026-02-27"]))
    got = risk.months(s)
    assert got[2025][10:12] == pytest.approx([10, -10]) and got[2025][12] == pytest.approx(-1)      # from the first day of the window
    assert got[2026][:2] == pytest.approx([10, -10]) and got[2026][12] == pytest.approx(-1) and got[2026][5] is None


def test_a_split_on_record_is_not_a_loss():
    raw = pd.DataFrame({"ALPHA": days(100, 102, 10.2, 10.3), "BETA": days(50, 51, 52, 53)})
    split = {"ALPHA": [(raw.index[2].date(), 10.0)], "BETA": [(raw.index[2].date(), 2.0)]}
    got = risk.mend(raw, split)
    assert list(got["ALPHA"]) == pytest.approx([10, 10.2, 10.2, 10.3])
    assert list(got["BETA"]) == [50, 51, 52, 53], "one the source has allowed for is left alone"
    assert list(raw["ALPHA"]) == [100, 102, 10.2, 10.3], "what is kept for others is not changed"
    crash = pd.DataFrame({"ALPHA": days(100, 102, 40, 41)})
    assert risk.mend(crash, split) is crash, "a fall of another size is a fall"


def test_a_large_move_is_asked_of_the_exchange():
    names = ("SPLIT", "ERROR", "CRASH", "GONE", "DARK")
    raw = pd.DataFrame({n: days(100, 100, 10, 11) for n in names})
    day = raw.index[2].date()
    theirs = {"SPLIT": (10, 100), "ERROR": (99, 100), "CRASH": (10, 100), "GONE": None, "DARK": False}
    got, untrue = risk.confirm(raw, lambda s, d: theirs[s] if d == day else 1 / 0, lambda s, d, r: 10.0 if s == "SPLIT" else None)
    assert list(got["SPLIT"]) == pytest.approx([10, 10, 10, 11])
    assert got["ERROR"].iloc[2] / got["ERROR"].iloc[1] == pytest.approx(0.99) and got["GONE"].iloc[2] == pytest.approx(got["GONE"].iloc[1])
    assert list(got["CRASH"]) == list(got["DARK"]) == [100, 100, 10, 11], "what did happen, or cannot be asked, is left as it is"
    assert {u.split()[0] for u in untrue} == {"ERROR", "GONE"} and raw["SPLIT"].iloc[0] == 100


def test_a_share_that_was_listed_later_is_no_gain():
    prices = pd.DataFrame({"ALPHA": days(100, 100, 110), "BETA": days(1, 500, 550)})
    prices.loc[prices.index[0], "BETA"] = None
    value, daily, _ = risk.carried(prices, {"ALPHA": 1, "BETA": 1})
    assert list(daily) == pytest.approx([0, 0.1]) and value.iloc[-1] == pytest.approx(110)
    assert risk.carried(prices[:0], {"ALPHA": 1})[0].empty


def test_the_records_own_splits_and_bonuses():
    rows = [SimpleNamespace(kind="SPLIT", ratio=Decimal(5), date=date(2026, 3, 2), asset=1, qty=Decimal(0)),
            SimpleNamespace(kind="BONUS", ratio=None, date=date(2026, 5, 4), asset=1, qty=Decimal(50))]
    desk = SimpleNamespace(assets=lambda: {1: {"symbol": "ALPHA"}}, members=lambda at: [1, 2], txns=lambda p: rows,
                           book=lambda p, d: SimpleNamespace(held=lambda a: (Decimal(100), Decimal(1))))
    assert common.shares_changed(desk, ("family", 1)) == {"ALPHA": [(date(2026, 3, 2), 5.0), (date(2026, 5, 4), 1.5)]}


def test_the_parts_are_of_the_whole_time():
    prices = pd.DataFrame({"ALPHA": days(100, 101, 102, 103), "BETA": days(1, 1, 50, 51)})
    prices.loc[prices.index[:2], "BETA"] = None
    _, daily, each = risk.carried(prices, {"ALPHA": 1, "BETA": 2})
    linked, weight = risk.attribute_returns(each, daily)
    assert weight.sum() == pytest.approx(100) and weight["BETA"] < 20
    assert linked.sum() == pytest.approx(((1 + daily).prod() - 1) * 100)


# ── the library ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_report_stands_on_one_shelf():
    shelved = [k for kinds in reports.SHELVES.values() for k in kinds]
    assert sorted(shelved) == sorted(KINDS_OF) and len(shelved) == len(set(shelved)) == 24
    assert len({common.slug(k) for k in KINDS_OF}) == 24
    assert all(about and len(about) < 90 for kinds in reports.SHELVES.values() for about in kinds.values())


def test_used_lately_names_each_report_once():
    made = [{"report": r, "choices": c} for r, c in (("Transactions", {}), ("Transactions", {}), ("Transactions", {"rep_period": "Last month"}), ("Gone", {}), ("Schedule 112A", {}))]
    assert [m["report"] for m in reports.lately(made)] == ["Transactions", "Transactions", "Schedule 112A"]
    assert len(reports.lately(made, 1)) == 1


def test_what_is_used_again_says_the_days_it_opens_on():
    at = {"at": "2026-12-20T10:00:00Z", "place": "Made up"}
    today_s = {**at, "report": "Portfolio summary", "days": "As on 20 Dec 2026 · close", "choices": {}}
    year = {**at, "report": "Transactions", "days": "01 Apr 2026 to 20 Dec 2026", "choices": {"rep_period": "This financial year"}}
    many = {**at, "report": "Multi-period returns", "days": "17 May 2018 to 20 Dec 2026", "choices": {"rep_spans": "Each quarter"}}
    assert [reports._days_of(m) for m in (today_s, year, many)] == ["Today", "This financial year", "Each quarter"]
    assert reports._days_of({**today_s, "choices": {"rep_on": "2026-12-20"}}) == today_s["days"]
    assert reports._again(today_s) == {"rep_on": "2026-12-20"} and reports._again(many) == many["choices"]
    assert reports._again(year) == {"rep_period": "Own dates", "rep_from": "2026-04-01", "rep_to": "2026-12-20"} and year["choices"] == {"rep_period": "This financial year"}


@pytest.fixture
def browser(monkeypatch):
    class Params(dict):
        to_dict = dict.copy

        def from_dict(self, d):
            self.clear()
            self.update(d)
    st = SimpleNamespace(session_state={}, query_params=Params())
    for m in (frame, common, page):
        monkeypatch.setattr(m, "st", st)
    monkeypatch.setattr(frame, "components_html", lambda *a, **k: None)
    return st


def arrive(st, path, **asked):
    st.query_params.from_dict(asked)
    frame.arrive(SimpleNamespace(assets=dict), path)
    return st.session_state


def test_a_report_and_its_days_stand_in_the_address(browser):
    s = arrive(browser, "reports", report="capital-gains-summary", period="last-financial-year")
    assert s["report"] == "Capital gains summary" and s["rep_period"] == "last-financial-year"
    s["rep_period"] = "Last financial year"             # as ``period`` finds it
    frame.leave("reports", '""')
    assert s["_address"] == {"report": "capital-gains-summary", "period": "last-financial-year"}
    s = arrive(browser, "reports")                      # Back, to the library
    assert s["report"] == "Capital gains summary", "no address at all is no step of the reader's"
    s = arrive(browser, "reports", at="family-1")
    assert s["report"] is None and "rep_period" not in s


@pytest.mark.parametrize("asked", [{"report": "no-such"}, {"report": "transactions", "period": "x" * 300, "from": "nonsense", "to": "9999-01-01"}])
def test_an_address_that_makes_no_sense_breaks_nothing(browser, asked):
    s = arrive(browser, "reports", **asked)
    assert s["report"] in (None, "Transactions") and "rep_from" not in s and "rep_to" not in s


@pytest.mark.parametrize("asked", ["performance-review", "advanced-performance-review"])
def test_a_report_is_found_by_the_name_on_screen_and_by_its_older_one(browser, asked):
    assert arrive(browser, "reports", report=asked)["report"] == "Advanced performance review"
    frame.leave("reports", '""')
    assert browser.session_state["_address"]["report"] == "performance-review"
    assert len({common.slug(reports.shown(k)) for k in KINDS_OF}) == 24


@pytest.mark.parametrize("asked, back, own", [({"window": "2Y"}, "2Y", None), ({"window": "1W"}, None, None), ({"from": "2025-01-06"}, "OWN", date(2025, 1, 6)), ({"from": "1990-01-01"}, None, None)])
def test_risk_opens_on_the_days_of_an_old_address(browser, asked, back, own):
    s = arrive(browser, "analytics", **asked)
    assert common.tab_now("performance") == "Risk" and s.get("risk_back") == back and s.get("risk_from") == own


def test_what_was_chosen_outlives_its_page(browser):
    s = browser.session_state
    s["perf_period"] = "Last 1 year"
    common.keep()
    del s["perf_period"]                                # as Streamlit forgets it, when another tab is open
    common.preset("perf_period", "All to date")
    assert s["perf_period"] == "Last 1 year"
    common.forget("perf_period")
    common.preset("perf_period", "All to date")
    assert s["perf_period"] == "All to date"


def test_a_report_on_screen_opens_its_shares(monkeypatch):
    seen = {}
    monkeypatch.setattr(reports, "ledger_table", lambda columns, groups, **k: seen.update(columns=columns, rows=groups[0]["rows"], **k))
    desk = SimpleNamespace(members=lambda at: [1], assets=lambda: {7: {"name": "Alpha"}}, txns=lambda p: [SimpleNamespace(asset=7)])
    r = Report("Made up", ["Asset name", "On", "Gain", "Gain %"], [["Alpha", date(2026, 1, 5), Decimal(-1200), Decimal("-3.5")], ["Beta", None, Decimal(5), None], ["Total", None, Decimal(-1195), None]],
               [0, 0, 0, 2], signed={"Gain", "Gain %"})
    reports._draw(desk, ("portfolio", 1), r)
    alpha, beta = seen["rows"]
    assert alpha["id"] == "7" and not alpha["plain"] and beta["plain"]
    assert alpha["cells"]["2"] == common.signed(Decimal(-1200), 0) and "." not in alpha["cells"]["2"]
    assert alpha["tone"] == {"2": -1, "3": -1} and seen["foot"]["cells"]["0"] == "Total"
    assert [c["label"] for c in seen["columns"] if c["keep"]] == ["Gain"]


def test_no_page_of_the_ledger_draws_the_old_analytics():
    source = (ROOT / "samhita.py").read_text("utf-8")
    ledger = source[source.index("def _ledger("):source.index("def main(")]
    assert not re.search(r"render_analysis_mode|calculate_metrics", ledger)
