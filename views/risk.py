"""Risk: how far today's holdings could have fallen, and how rough they are to hold. Their present quantities, at the closes of days gone by."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st

from core import actions
from core import risk as rk
from core.ledger import Desk, Scope
from core.tax import after
from ui.components import render_empty_state, render_kpi_strip
from ui.ledger_table import ledger_table
from views.common import (NONE, Past, card, dates_below, forget, go, measure, money, n_of, percent, preset, quiet, scope_family, scope_name, shares_changed, title, today, tone)

#: How far back: in an address, and in words. The months, or none where the reader names the day.
_BACK = {"6M": ("Last 6 months", 6), "1Y": ("Last 1 year", 12), "2Y": ("Last 2 years", 24), "3Y": ("Last 3 years", 36), "5Y": ("Last 5 years", 60),
         "MAX": ("Last 10 years", 120), "OWN": ("Since a day of your own", 0)}
_FIRST = date(2010, 1, 1)               # the earliest day of one's own
MINUS = "\u2212"
_LEAST = 5.0                            # per cent: a fall below it is a week's weather
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_FALLS = [dict(k="from", label="From the peak of"), dict(k="low", label="Lowest on"), dict(k="back", label="Back at the peak"), dict(k="depth", label="Fell", num=True, keep=True),
          dict(k="index", label="The index, same days", num=True)]
_MORE = [dict(k="name", label="Measure"), dict(k="mine", label="These holdings", num=True, keep=True), dict(k="index", label="The index", num=True)]
_EACH = [dict(k="name", label="Holding"), dict(k="weight", label="Average weight", num=True), dict(k="own", label="Return", num=True),
         dict(k="part", label="Contribution", sub="Percentage points", num=True, keep=True)]


# ── the address ──────────────────────────────────────────────────────────────────────────────────────────────────────
def read(asked: dict[str, str]) -> None:
    """Take the days from an address, those of before 4.6 included."""
    s = st.session_state
    forget("risk_back", "risk_from")
    try:
        own = date.fromisoformat(asked.get("from", ""))
    except ValueError:
        own = None
    if own and _FIRST <= own < today():
        s["risk_back"], s["risk_from"] = "OWN", own
    elif (back := asked.get("window", "").upper()) in _BACK and back != "OWN":
        s["risk_back"] = back


def address() -> dict[str, str]:
    s = st.session_state
    back = s.get("risk_back", "1Y")
    if back == "OWN":
        return {"from": s["risk_from"].isoformat()} if s.get("risk_from") else {}
    return {} if back == "1Y" else {"window": back.lower()}


# ── the page ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _since() -> tuple[date, str]:
    named = st.session_state.get("risk_back") == "OWN"
    with st.container(key="perf-controls"):
        a, b, *_ = st.columns([1.3, 1.1, 1.1, 1.6, 1.2])
    preset("risk_back", "1Y")
    back = a.selectbox("Period", list(_BACK), format_func=lambda k: _BACK[k][0], key="risk_back", label_visibility="visible" if named else "collapsed")
    if back != "OWN":
        words = _BACK[back][0].lower()
        return after(today(), -_BACK[back][1]), "the last year" if back == "1Y" else f"the {words}"
    preset("risk_from", after(today(), -12))
    day = b.date_input("From", min_value=_FIRST, max_value=today() - timedelta(days=7), key="risk_from", format="DD/MM/YYYY")
    return day, f"since {day:%d %b %Y}"


def _sound(desk: Desk, prices: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """The source's closes, with every large move in them checked against the exchange's own."""
    found = rk.jumps(prices)[:12]
    if not found:
        return prices, []
    past = Past(desk, [d.date() for _, d, _ in found])

    def session(symbol: str, day: date):
        return False if past.on(day) != day else past.quotes(day).get(symbol)

    def split(symbol: str, day: date, ratio: float) -> float | None:
        some, _ = actions.look(day - timedelta(days=1), day + timedelta(days=1))
        news = [float(a.value) + (a.kind == "BONUS") for a in some if a.symbol == symbol and a.kind in ("SPLIT", "BONUS") and a.value]
        return next((n for n in news if 0.75 < n * ratio < 1.34), None)
    return rk.confirm(prices, session, split)


def _index(desk: Desk, at: Scope, days: pd.DatetimeIndex) -> tuple[str, pd.Series]:
    """This portfolio's benchmark on these days, from 100; empty where its history is not known for all of them."""
    what = desk.benchmark(at, scope_family(desk, at))
    name, m = desk.measures()[what], measure(desk, what)
    if m is None or not len(days):
        return name, pd.Series(dtype=float)
    start = [i.at(days[0].date()) for i, _ in m.parts]
    if None in start:
        return name, pd.Series(dtype=float)
    level = [[i.at(d.date()) for d in days] for i, _ in m.parts]
    return name, pd.Series([sum(100 * w * v[n] / s for (_, w), v, s in zip(m.parts, level, start)) if all(v[n] is not None for v in level) else None
                            for n in range(len(days))], index=days, dtype=float).dropna()


def _day(d: pd.Timestamp) -> str:
    return f"{d:%d %b %Y}"


def _colour(v: float) -> str:
    return "neutral" if v != v or not tone(v) else "danger" if v < 0 else "success"


def _say(v: float, form: str = "%") -> str:
    """A measure in words: ``%`` signed per cent, ``size`` per cent without a sign, ``ratio`` a plain number."""
    if v is None or v != v:
        return NONE
    return percent(v) if form == "%" else f"{abs(v):.1f}%" if form == "size" else f"{round(v, 2) + 0:.2f}".replace("-", MINUS)


def render(desk: Desk, at: Scope, quotes: dict, bar, history: Callable, retry: Callable[[str], None]) -> None:
    """``bar``: where the page's title goes. ``history``: symbols and a first day → their closes since, on the exchange's trading days."""
    def head(answer: str) -> None:
        with bar:
            title("Performance", f"{answer} This is not your record: that is under Return.")
    name, held = escape(scope_name(desk, at)), [h for h in desk.holdings(at, quotes) if h.qty]
    if not held:
        head("Today's holdings, carried back.")
        render_empty_state("Nothing is held here now", "Risk is told of what is held today. What was sold is under Return.", eyebrow=scope_name(desk, at))
        return
    since, words = _since()
    size: dict[str, float] = {}
    for h in held:
        if h.symbol:
            size[h.symbol] = size.get(h.symbol, 0.0) + float(h.qty)
    prices = history(sorted(size), since)[0] if size else pd.DataFrame()
    if prices.empty:
        head("Today's holdings, carried back.")
        render_empty_state("No past prices", "They could not be read. This is usually a passing fault at the source." if size else
                           "None of these holdings has a symbol, so their past prices cannot be looked up.", eyebrow=scope_name(desk, at))
        if size:
            retry("retry-history")
        return
    prices, untrue = _sound(desk, rk.mend(prices, shares_changed(desk, at)))
    value, daily, each = rk.carried(prices, size)
    if len(daily) < 2:
        head("Today's holdings, carried back.")
        render_empty_state("Too few days", "Choose a longer time: at least three trading days are needed.", eyebrow=scope_name(desk, at))
        return
    index_name, level = _index(desk, at, value.index)
    m = rk.compute_metrics(daily, level.pct_change(fill_method=None).dropna() if len(level) > 2 else None)
    fell = rk.falls(value)
    now = float(sum(h.value for h in held))
    deep = f"would at worst have stood {abs(m['max_drawdown']):.1f}% below its peak" if fell else "would not have fallen from its peak"
    whole = words if words.startswith("since") else f"all through {words}"
    head(f"Held as it is today {whole}, {name} {deep}.")

    table = rk.months(value)
    known = [(v, y, i) for y, row in table.items() for i, v in enumerate(row[:12]) if v is not None]
    worst = min(known, default=None)
    their = rk.compute_metrics(level.pct_change(fill_method=None).dropna()) if len(level) > 2 else None
    render_kpi_strip([
        dict(label="Maximum drawdown", value=percent(fell[0].depth) if fell else "None", subtext=f"₹{money(-fell[0].depth / 100 * now, 0)} on today's value" if fell else "Never below its peak",
             color_class="danger" if fell else "neutral"),
        dict(label="Worst month", value=percent(worst[0]) if worst else NONE, subtext=f"{_MONTHS[worst[2]]} {worst[1]}" if worst else "No month in these days", color_class=_colour(worst[0]) if worst else "neutral"),
        dict(label="Volatility", value=_say(m["volatility"], "size"), subtext=f"{index_name}: {_say(their['volatility'], 'size')}" if their else "A year"),
        dict(label="Beta", value=_say(m["beta"], "ratio") if m["beta"] == m["beta"] else NONE, subtext=f"For each 1% move in {index_name}"),
    ], max_cols=4, key="kpi-risk")
    said, cure = _left_out(held, prices, now, untrue)
    quiet(desk, said, cure)
    days = f"{value.index[0]:%d %b %Y} to {value.index[-1]:%d %b %Y}"
    _chart(value, level, index_name, days)
    _deepest(fell, level, index_name)
    _by_month(table, value)
    with st.expander("More measures"):
        _more(m, their, daily, index_name, words)
        _attributed(desk, held, prices, each, daily)


def _left_out(held: list, prices: pd.DataFrame, now: float, untrue: list[str]) -> tuple[list[str], str]:
    """What these figures are without, and what to be wary of in them."""
    rows, said = prices.notna().sum(), []
    absent = [h for h in held if not h.symbol or rows.get(h.symbol, 0) < 2]
    late = [h for h in held if h not in absent and pd.isna(prices[h.symbol].iloc[0])]

    def some(names: list[str]) -> str:
        names = list(dict.fromkeys(escape(n) for n in names))
        return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    if absent:
        part = float(sum(h.value for h in absent)) / now * 100 if now else 0
        said.append(f"Left out, as no past prices are known: {some([h.name for h in absent])}, {part:.1f}% of the value.")
    if late:
        there = float(sum(h.value for h in held if h not in absent and h not in late)) / now * 100 if now else 0
        said.append(f"Counted only from their first price: {some([h.name for h in late])}. The earliest days rest on {there:.0f}% of today's value.")
    if untrue:
        said.append(f"The exchange knows of no such move, so it is not counted: {', '.join(escape(j) for j in untrue[:3])}.")
    if jumps := rk.large_moves(prices):
        said.append(f"Counted as it is: {', '.join(escape(j) for j in jumps[:3])}. A demerger looks like this.")
    return said, "Give a symbol" if any(not h.symbol for h in absent) else ""


def _chart(value: pd.Series, level: pd.Series, index_name: str, days: str) -> None:
    import plotly.graph_objects as go_

    from ui.theme import PLOTLY_CONFIG, chart_color, chart_layout, chart_rgba, fix_hover_formats, style_axes
    fig = go_.Figure()
    for name, series, look in (("These holdings", value, dict(mode="lines", fill="tozeroy", fillcolor=chart_rgba("rose", 0.16), line=dict(color=chart_color("rose"), width=1.6))),
                               (index_name, level, dict(mode="lines", line=dict(color=chart_color("slate"), width=1.6, dash="dot")))):
        if len(series) > 1:
            under = (series / series.cummax() - 1) * 100
            fig.add_trace(go_.Scatter(x=under.index, y=under.values, name=name, customdata=[percent(v) for v in under.values], hovertemplate="%{customdata}<extra>%{fullData.name}</extra>", **look))
    fig.update_layout(**chart_layout(height=300, show_legend=False, margin=dict(l=16, r=16, t=16, b=30)))
    style_axes(fig)
    fig.update_yaxes(ticksuffix="%", side="right")
    dates_below(fig)
    with card("risk-falls", "Drawdown from peak", context=days, marks=[(t.name, t.line.color, t.line.dash or "solid") for t in fig.data]):
        fix_hover_formats(fig)
        st.plotly_chart(fig, width="stretch", key="chart-risk-falls", config=PLOTLY_CONFIG)


def _deepest(fell: list[rk.Fall], level: pd.Series, index_name: str) -> None:
    some = [f for f in fell if f.depth <= -_LEAST][:5]
    rows = []
    for n, f in enumerate(some):
        theirs = float(level.asof(f.low) / level.asof(f.peak) - 1) * 100 if len(level) and level.index[0] <= f.peak else None
        rows.append({"id": str(n), "plain": True, "tone": {"depth": -1, "index": tone(theirs or 0)},
                     "cells": {"from": _day(f.peak), "low": _day(f.low), "back": f"{_day(f.back)}, after {(f.back - f.peak).days} days" if f.back is not None else "Not yet",
                               "depth": percent(f.depth), "index": NONE if theirs is None else percent(theirs)}})
    columns = [{**c, "label": f"{index_name}, same days"} if c["k"] == "index" else c for c in _FALLS]
    with card("risk-deepest", "Largest drawdowns", meta=f"{n_of(len(some), 'fall')} of {_LEAST:.0f}% or more"):
        ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="risk_falls", fixed=True, empty=f"No fall of {_LEAST:.0f}% or more in these days.")


def _by_month(table: dict[int, list[float | None]], value: pd.Series) -> None:
    """Each month's return, darker the further from nothing."""
    first, most = value.index[0], max((abs(v) for row in table.values() for v in row[:12] if v is not None), default=1) or 1

    def cell(v: float | None, whole: bool) -> str:
        if v is None:
            return "<td></td>"
        v = round(v, 1)
        hue = "--emerald" if v > 0 else "--rose"
        shade = "" if whole or not v else f' style="background:color-mix(in srgb, var({hue}) {5 + abs(v) / most * 20:.0f}%, transparent)"'
        said = f"{v:+.1f}".replace("-", MINUS) if v else "0.0"          # not "−0.0"
        return f'<td{shade}>{said}</td>'
    part = first.year if (first.month, first.day) > (1, 5) else None
    body = "".join(f'<tr><th scope="row">{y}{"*" if y == part else ""}</th>{"".join(cell(v, i == 12) for i, v in enumerate(row))}</tr>' for y, row in reversed(table.items()))
    with card("risk-months", "Monthly returns", meta="Per cent", note=f"* {part} counts from {first:%d %b}." if part else ""):
        st.markdown(f'<div class="months{" late" if value.index[-1].month > 6 else ""}" tabindex="0" role="region" aria-label="Return of each month"><table><thead><tr><th></th>{"".join(f"<th>{m}</th>" for m in _MONTHS)}<th>Year</th></tr></thead>'
                    f"<tbody>{body}</tbody></table></div>", unsafe_allow_html=True)


def _more(m: dict, their: dict | None, daily: pd.Series, index_name: str, words: str) -> None:
    rate = f"{rk.RF_RATE * 100:.1f}%"

    def row(name: str, about: str, mine: float, other: float | None = None, form: str = "%", coloured: bool = False) -> dict:
        return {"id": name, "plain": True, "tone": {"mine": tone(mine) if coloured and mine == mine else 0},
                "cells": {"name": [name, about], "mine": _say(mine, form), "index": "" if other is None else _say(other, form)}}
    get = (lambda k: their[k]) if their else (lambda k: None)
    rows = [row("Return", f"Of today's holdings {words if words.startswith('since') else 'over ' + words}, without dividends", m["total_return"], get("total_return"), coloured=True)]
    if m["annualised"]:
        rows.append(row("Return a year", "The same, as a yearly rate", m["cagr"], get("cagr"), coloured=True))
    rows += [row("Best day", _day(daily.idxmax()), m["best_day"], get("best_day")), row("Worst day", _day(daily.idxmin()), m["worst_day"], get("worst_day")),
             row("Value at risk (95%)", "One day in twenty was this bad or worse", m["var_95"], get("var_95")),
             row("Expected shortfall (95%)", "The average of those worst days", m["cvar_95"], get("cvar_95")),
             row("Sharpe ratio", f"Return for its volatility, over {rate} a year without risk", m["sharpe"], get("sharpe"), "ratio"),
             row("Sortino ratio", "Return for its falls: only the days below that rate count as risk", m["sortino"], get("sortino"), "ratio"),
             row("Calmar ratio", "The yearly return over the maximum drawdown. Needs a year", m["calmar"], get("calmar"), "ratio")]
    if their:
        rows += [row("Alpha", f"Return beyond the index{', a year' if m['annualised'] else ''}, after its beta to {index_name}", m["alpha"], coloured=True),
                 row("Up capture", f"Of every 100% {index_name} gained, these gained", m["up_capture"], form="size"),
                 row("Down capture", f"Of every 100% {index_name} lost, these lost", m["down_capture"], form="size"),
                 row("Correlation", "1 moves with it always, 0 not at all", m["correlation"], form="ratio"),
                 row("Tracking error", "How far the two stray from each other in a year", m["tracking_error"], form="size"),
                 row("Information ratio", "Excess return for each point of tracking error. Needs a year", m["info_ratio"], form="ratio")]
    columns = [{**c, "label": index_name} if c["k"] == "index" else c for c in _MORE] if their else _MORE[:2]
    with card("risk-more", f"These holdings and {index_name}" if their else "These holdings"):
        ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="risk_more", fixed=True, tall=900)


def _attributed(desk: Desk, held: list, prices: pd.DataFrame, each: pd.DataFrame, daily: pd.Series) -> None:
    linked, weight = rk.attribute_returns(each, daily)
    rows = []
    for symbol, h in {h.symbol: h for h in held if h.symbol in each.columns}.items():
        closes = prices[symbol].dropna()
        if len(closes) > 1 and linked.get(symbol) == linked.get(symbol):
            own, part, share = float(closes.iloc[-1] / closes.iloc[0] - 1) * 100, float(linked[symbol]), float(weight.get(symbol, 0.0))
            rows.append({"id": str(h.asset), "tone": {"own": tone(own), "part": tone(part)}, "sort": {"weight": share, "own": own, "part": part},
                         "cells": {"name": h.name, "weight": f"{share:.1f}%", "own": percent(own), "part": percent(part).rstrip("%")}})
    rows.sort(key=lambda r: -r["sort"]["part"])
    foot = {"tone": {"part": tone(sum(r["sort"]["part"] for r in rows))}, "cells": {"name": "Total", "part": percent(sum(r["sort"]["part"] for r in rows)).rstrip("%")}}
    with card("risk-each", "Contribution by holding", meta=f"{len(rows)} holding{'' if len(rows) == 1 else 's'}"):
        chosen = ledger_table(_EACH, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="risk_each", foot=foot)
    if chosen and chosen[1].isdigit():
        go("holdings", holding=int(chosen[1]), tab_share="Overview")
