"""What the pages say, held against the code that makes it."""

import ast
import datetime as dt
import io
import sys
import tokenize
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import samhita as app  # noqa: E402

app.log.enabled = False
TODAY = app._today_ist()
SOURCE = (ROOT / "samhita.py").read_text(encoding="utf-8")
LOOSE = {"render_note", "render_control_hint", "caption"}
INPUTS = {"selectbox", "date_input", "text_input", "number_input", "multiselect", "slider", "segmented_control", "toggle"}


def _calls(source: str, names: set) -> list:
    """Calls to any of ``names``, but for those inside an expander, which is a box."""
    found = []

    def walk(node, boxed):
        if isinstance(node, ast.With):
            boxed = boxed or any("expander" in ast.dump(i.context_expr) for i in node.items)
        if isinstance(node, ast.Call) and not boxed and (
                getattr(node.func, "id", "") in names or getattr(node.func, "attr", "") in names):
            found.append(node)
        for child in ast.iter_child_nodes(node):
            walk(child, boxed)
    walk(ast.parse(source), False)
    return found


def book(**quotes):
    """A frame as the page has it: SYMBOL=(price, previous close, from an earlier session)."""
    df = pd.DataFrame([(s, p, c, e) for s, (p, c, e) in quotes.items()],
                      columns=["SYMBOL", "FETCHED PRICE", "PREV CLOSE", "SETTLED"])
    df["PRICE ASOF"] = TODAY - dt.timedelta(days=3)
    df["TODAY CHANGE"] = np.where(app._measured(df), df["FETCHED PRICE"] - df["PREV CLOSE"], 0.0)
    return df


def test_no_line_stands_loose_between_panels():
    assert _calls("render_note('x')", LOOSE)
    assert not _calls("with st.expander('a'):\n    render_note('x')", LOOSE)
    assert not _calls(SOURCE, LOOSE)


def test_every_input_has_a_help_note():
    calls = _calls(SOURCE, INPUTS)
    assert calls
    for c in calls:
        assert any(k.arg == "help" for k in c.keywords), c.lineno


def test_a_holding_with_no_price_is_not_said_to_have_stood_still():
    read = app.today_read(book(AAA=(11.0, 10.0, False), BBB=(9.0, 10.0, False), CCC=(5.0, 5.0, False),
                               DDD=(np.nan, np.nan, False), EEE=(8.0, 7.0, True)))
    assert read.startswith("1 holding rose, 1 fell and 1 did not move. 2 holdings had no price to measure.")
    assert app.today_read(book(DDD=(np.nan, np.nan, False))) == "No holding has a price from this session to measure."


@pytest.mark.parametrize("source, said", [("nse:live", False), ("bse:live", False), ("yahoo:quote", False), ("", False),
                                          ("yahoo:history", True), ("nse:bhavcopy", True)])
def test_a_live_price_is_not_called_not_live(monkeypatch, source, said):
    monkeypatch.setattr(app, "_nse_open", lambda: True)
    df = book(AAA=(11.0, 10.0, False), BBB=(9.0, 10.0, False)).assign(**{"PRICE SOURCE": ["yahoo:quote", source]})
    notices = {n["title"]: n["body"] for n in app._quote_notices(df)}
    assert ("Not all prices are live" in notices) == said
    if said:
        assert notices["Not all prices are live"].startswith("1 of 2 holdings ") and ":" not in app._source_name(source)


@pytest.mark.parametrize("back, day", [(0, "Today"), (2, "Last Session")])
def test_a_move_is_called_todays_only_on_its_day(monkeypatch, back, day):
    app.st.cache_data.clear()
    quote = app.Quote(110.0, 100.0, "yahoo:quote", TODAY - dt.timedelta(days=back))
    monkeypatch.setattr(app, "_TIERS", (("TIER 1", "a · b", lambda pending: {"AAA": quote}),))
    held = pd.DataFrame([("a", "AAA", 1, 90)], columns=["ASSET NAME", "SYMBOL", "QUANTITY", "AVERAGE PRICE"])
    assert app.calculate_metrics(held)[1]["Day"] == day


def test_the_window_is_not_told_as_the_accounts_record():
    m = {"total_return": 5.0, "benchmark_return": 1.5, "max_drawdown": -9.0}
    for window in app.TIMEFRAMES:
        said = app.window_read(m, pd.Series({"AAA": 5.0}), window)
        assert said.startswith(f"Over {app.WINDOW_WORDS[window]} today's holdings would have returned")
    assert "since 03 Mar 2025, the first price of any holding" in app.window_read(m, pd.Series(dtype=float), "MAX",
                                                                                 dt.date(2025, 3, 3))


def test_the_window_sentence_is_true_of_every_stretch():
    """Read over many stretches of made-up history: what it says of the index and of the holdings holds."""
    rng, days = np.random.default_rng(4), pd.bdate_range("2024-01-01", periods=300)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, .012, (300, 3)), axis=0)), days, ["AAA", "BBB", "CCC"])
    index = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, .009, 300))), days)
    seen = set()
    for end in range(30, 300, 6):
        cut = prices.iloc[end - 25:end]
        port = cut.sum(axis=1).pct_change().dropna()
        m = app.compute_metrics(port, index.iloc[end - 25:end].pct_change().dropna())
        linked, _ = app.attribute_returns(cut, port)
        said = app.window_read(m, linked, "1M")
        assert ("ahead." in said) == (round(m["total_return"], 2) > round(m["benchmark_return"], 2))
        assert (f"{linked.idxmin()}</strong> cost" in said) == (linked.min() <= -0.005)
        assert (f"{linked.idxmax()}</strong> added" in said) == (linked.max() >= 0.005)
        assert linked.sum() == pytest.approx(m["total_return"])            # "together they make the whole of it"
        seen.add("ahead." in said)
    assert seen == {True, False}


def test_a_figure_that_cannot_be_measured_is_a_dash():
    short = pd.Series([.01, -.02, .01], pd.bdate_range("2026-12-01", periods=3))
    m = app.compute_metrics(short, short)
    assert app._stat(m["cagr"], "+.2f", "%") == "—" and app._tint(m["cagr"]) == ""
    detail = SOURCE[SOURCE.index('("Period Return"'):]
    assert "_cg:" not in detail and "_tr:" not in detail                    # formatted by hand they read "nan%"


def test_value_at_risk_is_one_day_in_twenty():
    r = pd.Series(np.random.default_rng(1).normal(0, .01, 1000), pd.bdate_range("2020-01-01", periods=1000))
    m = app.compute_metrics(r)
    assert (r * 100 < m["var_95"]).mean() == pytest.approx(.05, abs=.002)
    assert m["cvar_95"] == pytest.approx((r[r * 100 <= m["var_95"]] * 100).mean())


def test_one_figure_has_one_limit():
    assert SOURCE.count("TOP5_HEAVY") >= 5 and "top5 > 60" not in SOURCE
    assert (app._more_up(3, 1), app._more_up(1, 3), app._more_up(2, 2)) == ("success", "danger", "neutral")
    assert (app._by_sign(0.0), app._tint(0.0)) == ("neutral", "")


def test_the_export_uses_the_pages_words():
    df = book(AAA=(11.0, 10.0, False), BBB=(np.nan, np.nan, False))
    df = df.assign(**{"PRICE SOURCE": ["yahoo:history", ""], "CURR. VALUE": 1.0, "WT": 50.0})
    back = pd.read_excel(app.BytesIO(app.to_excel(df)))
    assert {"VALUE", "WEIGHT %", "PRICE FROM", "DAY CHANGE"} <= set(back.columns) and "WT" not in back
    assert back["PRICE FROM"].tolist() == ["Yahoo daily", "No price, at cost"]


def test_a_failure_shows_no_error_of_the_program():
    drawn = SOURCE[SOURCE.index("def _safe_render"):SOURCE.index("def _page_dashboard")]
    assert "usage.broken(name, exc)" in drawn and "str(exc)" not in drawn and "type(exc)" not in drawn


def test_words_that_were_not_true_or_not_plain_are_gone():
    said = " ".join(n.value for n in ast.walk(ast.parse(SOURCE)) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                    and '"""' not in n.value)
    for old in ("source hierarchy", "Since inception", "Unique positions", "Bull market", "Bear market", "Batting avg",
                "Risk-Return Profile", "transient upstream", "Avg Winner", "Effective N", "Win Rate", "Div Ratio"):
        assert f'"{old}' not in SOURCE and f"{old}</" not in said, old


HOLDINGS = {"a full book": (40, True), "a small book": (3, True), "one holding": (1, True), "no price at all": (3, False)}


@pytest.mark.parametrize("name", HOLDINGS)
def test_every_page_is_drawn_to_its_last_box(monkeypatch, name):
    """Each page on made-up data, straight through: a name used twice stopped the Dashboard at its last box."""
    n, priced = HOLDINGS[name]
    rng, symbols = np.random.default_rng(2), [f"S{i:02d}" for i in range(n)]
    app.st.cache_data.clear()
    quotes = {s: app.Quote(100.0 + i, 101.0, "yahoo:quote", TODAY - dt.timedelta(days=i % 2)) for i, s in enumerate(symbols)}
    monkeypatch.setattr(app, "_TIERS", (("TIER 1", "a · b", lambda pending: quotes if priced else {}),))
    monkeypatch.setattr(app, "_nse_bhavcopy", lambda: ({}, None))
    days = pd.bdate_range(end=TODAY, periods=300)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, .01, (300, n)), axis=0)), days, symbols)
    index = pd.DataFrame({app.BENCHMARK_NAME: 100 * np.exp(np.cumsum(rng.normal(0, .01, 300)))}, days)
    held = pd.DataFrame([(s, s, 5, 90 + 2 * i) for i, s in enumerate(symbols)],
                        columns=["ASSET NAME", "SYMBOL", "QUANTITY", "AVERAGE PRICE"])
    df, metrics = app.calculate_metrics(held)
    said = []
    monkeypatch.setattr(app, "render_metric_card", lambda label, value, **k: said.append((label, value)))
    monkeypatch.setattr(app, "render_kpi_strip", lambda items, **k: said.extend((i["label"], i["value"]) for i in items))
    monkeypatch.setattr(app, "render_rail_readout", lambda rows: said.extend((k, v) for k, v, _ in rows))
    app._render_dashboard(df, metrics)
    assert said[-1][0] == "Entropy"
    for back in (300, 60, 5):                                             # over a year, under one, and too short to measure
        monkeypatch.setattr(app, "_load_history", lambda *a, b=back: (prices.iloc[-b:], index.iloc[-b:]))
        app._render_position(df, metrics)
        app.render_analysis_mode(df, metrics)
        assert said[-1][0] == "Treynor"
    assert not [s for s in said if "nan" in str(s[1]).lower()]


# ── the ledger ──────────────────────────────────────────────────────────────
def _too_new(source: str) -> list[int]:
    """Lines whose f-string holds its own quote mark or a backslash within the braces: before Python 3.12 the file does not load."""
    found, inside = [], []
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        kind = tokenize.tok_name[t.type]
        if kind == "FSTRING_START":
            quote = t.string.lstrip("rRfFbBuU")
            if any(quote[0] == q for q in inside if len(q) == 1):
                found.append(t.start[0])
            inside.append(quote)
        elif kind == "FSTRING_END":
            inside.pop()
        elif kind == "STRING" and inside:
            quote = t.string.lstrip("rRfFbBuU")[0]
            if any(quote == q for q in inside if len(q) == 1) or "\\" in t.string:
                found.append(t.start[0])
    return found


CODE = [p for p in [ROOT / "samhita.py", *ROOT.glob("views/*.py"), *ROOT.glob("core/**/*.py"), *ROOT.glob("ui/**/*.py")]]


@pytest.mark.skipif(sys.version_info < (3, 12), reason="an older Python says so itself")
def test_the_app_loads_on_every_python_the_readme_names():
    assert _too_new('x = f"{d["a"]}"') == [1] and _too_new("x = f'{a.replace(\"-\", \"\\\\\")}'") == [1]
    assert not _too_new("x = f\"{d['a']}\"")
    assert "3.11" in (ROOT / "README.md").read_text(encoding="utf-8")
    for p in CODE:
        assert not _too_new(p.read_text(encoding="utf-8")), p.name


def _helps(source: str) -> list[ast.Constant]:
    return [k.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call) for k in n.keywords
            if k.arg == "help" and isinstance(k.value, ast.Constant) and k.value.value]


def test_a_help_note_is_a_sentence():
    assert not _helps("st.button('x', help='Read it')")[0].value.endswith(".")
    for p in CODE:
        for h in _helps(p.read_text(encoding="utf-8")):
            assert h.value.rstrip()[-1] in ".?!", f"{p.name}:{h.lineno} {h.value}"


def test_a_loss_too_small_to_show_has_no_minus():
    from views import risk
    assert risk._say(-0.001, "ratio") == "0.00" and risk._say(-0.4, "ratio") == "\u22120.40"


def test_a_count_carries_its_noun():
    from views.performance import _told
    rows = [{"sort": {"gain": g}, "cells": {"name": n}} for n, g in (("A", 5.0), ("C", 1.0), ("B", -2.0))]
    assert _told(rows, "from then to now", "Share").endswith("2 shares gained and 1 lost.")
    assert _told(rows[1:], "from then to now", "Person").endswith("1 person gained and 1 lost.")
