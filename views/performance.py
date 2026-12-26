"""Performance: any period's opening value, money in and out, income and gain; the return beside the indices; and what each part brought."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from html import escape

import pandas as pd
import streamlit as st

from core import indices
from core import performance as pf
from core.engine import ZERO
from core.ledger import Desk, Scope
from ui.components import panel, render_chart_panel, render_empty_state, render_kpi_strip, render_notice_rail, render_table_panel
from ui.ledger_table import ledger_table
from views.common import (NONE, a_year, door, go, measure, money, percent, period, preset, rupees, scope_family, scope_name, signed, teller, today, title, tone, unpriced, unread)

_MOST = 5
_COLUMNS = [dict(k="name", label="Name"), dict(k="opening", label="Opening value", num=True), dict(k="inflow", label="Put in", num=True),
            dict(k="outflow", label="Taken out", num=True), dict(k="income", label="Income", num=True), dict(k="gain", label="Gain", num=True),
            dict(k="rate", label="Return", num=True), dict(k="closing", label="Closing value", num=True, keep=True, under="gain")]


def _colour(v: float | Decimal | None) -> str:
    return "neutral" if v is None else {1: "success", -1: "danger", 0: "neutral"}[tone(v)]


def _cells(name: str, x: pf.Line, yearly: bool) -> dict:
    rate, how = x.rate(yearly)
    cells = {"name": name, "opening": money(x.opening), "inflow": money(x.inflow), "outflow": money(x.outflow), "income": money(x.income),
             "gain": [signed(x.gain), percent(x.percent)], "rate": [a_year(rate) if how == "XIRR" else percent(rate), how if rate is not None else ""], "closing": money(x.closing)}
    sort = {k: float(getattr(x, k)) for k in ("opening", "inflow", "outflow", "income", "gain", "closing")} | {"rate": rate if rate is not None else -1e9}
    return {"cells": cells, "sort": sort, "tone": {"gain": tone(x.gain), "rate": tone(rate or 0)}}


def _controls(desk: Desk, at: Scope) -> tuple[date, date, list[str], bool]:
    a, d, b, c = st.columns([1.6, 1.6, 1.1, 1.1])
    with a:
        since, until = period(desk, at, "perf", b, c, "All to date", more=True)
    under = d.selectbox("Returns under a year", list(pf.UNDER), key="perf_under", help="Three good months read as a yearly rate promise a year like them, so "
                        "a short period is told as it is, unless you ask.")
    names = desk.measures()
    first = desk.benchmark(at, scope_family(desk, at))
    start = list(dict.fromkeys([first, indices.FIRST, "^BSESN", "^CRSLDX"]))
    key = f"perf_beside_{first}"
    if any(k not in names for k in st.session_state.get(key, ())):          # a blend since deleted
        st.session_state.pop(key)
    preset(key, start)
    chosen = st.multiselect("Set beside", list(names), format_func=names.get, max_selections=_MOST, key=key, placeholder="Up to five indices or blends",
                            help="The first is this portfolio's benchmark, chosen under Settings, Benchmarks. Blends are made there too.")
    return since, until, chosen, pf.UNDER[under]


def render(desk: Desk, at: Scope, quotes: dict, bar) -> None:
    """``bar``: where the page's title goes, above its tabs. What it says is known only when the figures are."""
    name = scope_name(desk, at)
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=None)
    if begun is None:
        with bar:
            title("Performance")
        render_empty_state("Nothing is recorded here yet", "Give it purchases and sales from the list of transactions." if at[0] == "strategy" else
                           "Performance is worked out from the transactions. Import or enter them first.", eyebrow=name)
        return
    since, until, chosen, yearly = _controls(desk, at)
    since = max(since, begun)
    if since > until:
        with bar:
            title("Performance")
        render_empty_state("Nothing was held then", f"The record begins on {begun:%d %b %Y}.", eyebrow=name)
        return
    days = [until] + ([since - timedelta(days=1)] if since > begun else [])
    told = teller(desk, at, quotes, days)
    some = pf.whole(desk, at, since, until, told)
    x = pf.together(some, since, until)
    rate, how = x.rate(yearly)
    with bar:
        said = "neither gained nor lost" if not tone(x.gain) else f"{'gained' if x.gain > 0 else 'lost'} ₹{money(abs(x.gain), 0)}"
        rated = "" if rate is None else f", {a_year(rate)} a year (XIRR)" if how == "XIRR" else f", {percent(rate)} over the period"
        title("Performance", f"{escape(name)} {said} from {since:%d %b %Y} to {until:%d %b %Y}{rated}. This is the return on the money truly put in.")
    notes = unread(told.unread)
    if blank := unpriced(told, days):
        notes.append({"kind": "info", "title": "No price", "body": f"{len(blank)} stand{'s' if len(blank) == 1 else ''} at cost on one of these days: the NSE has no price for "
                      f"{'it' if len(blank) == 1 else 'them'} then, or no symbol is set."})
    if lost := [s for s in desk.unmatched(at) if since <= s["date"] <= until]:
        notes.append({"kind": "warning", "title": "Sales with no purchase", "body": f"Some shares were sold with no purchase {'of theirs in this strategy' if at[0] == 'strategy' else 'recorded'}. "
                      f"What they brought, ₹{money(sum((s['proceeds'] for s in lost), ZERO), 0)}, is left out here: counted without its cost, it would read as pure profit."})
    render_notice_rail(notes)
    if lost and at[0] != "strategy":
        door(desk, "To settle", "Settle them")
    start = f"{since - timedelta(days=1):%d %b %Y}"
    render_kpi_strip([
        dict(label="Opening value", value=f"₹{money(x.opening, 0)}", subtext=f"Close of {start}" if x.opening else "The record begins here" if since == begun else "Nothing was held"),
        dict(label="Put in", value=f"₹{money(x.inflow, 0)}", subtext="Purchases, with charges"),
        dict(label="Taken out", value=f"₹{money(x.outflow, 0)}", subtext="Sales, after charges"),
        dict(label="Income", value=f"₹{money(x.income, 0)}", subtext="Dividends, before tax"),
        dict(label="Closing value", value=f"₹{money(x.closing, 0)}", subtext="Now" if until >= today() else f"Close of {until:%d %b %Y}"),
        dict(label="Total gain", value=rupees(x.gain), subtext=f"{percent(x.percent)} of the money put in", color_class=_colour(x.gain)),
        dict(label="Return", value=a_year(rate), subtext="A year (XIRR)" if how == "XIRR" else "Over the period, not a year", color_class=_colour(rate)),
        dict(label="Realised gain", value=rupees(x.realised), subtext="On what was sold", color_class=_colour(x.realised)),
    ], max_cols=4, key="kpi-performance")
    _beside(desk, x, since, until, chosen, yearly)
    _parts(desk, at, some, since, until, told, yearly)


def _beside(desk: Desk, x: pf.Line, since: date, until: date, chosen: list[str], yearly: bool) -> None:
    if not chosen or not x.cash:
        return
    mine, how = x.rate(yearly)
    names, rows, bars, silent = desk.measures(), [], [("You", mine)], []
    with st.spinner("Reading the indices"):
        got = {k: measure(desk, k) for k in chosen}
    for k in chosen:
        m = got[k]
        other = pf.same_money(x, m) if m else None
        own = pf.growth(m, since, until) if m else None
        if other is None:
            silent.append(names[k])
            continue
        theirs = other.xirr if how == "XIRR" else other.percent
        bars.append((names[k], theirs))
        ahead = x.closing - other.closing
        rows.append([names[k], NONE if own is None else percent(own[0]) + (" a year" if own[1] else ""), a_year(theirs) if how == "XIRR" else percent(theirs), f"₹{money(other.closing, 0)}",
                     rupees(ahead), "Ahead" if ahead > 0 else "Behind" if ahead < 0 else "Level"])
    if rows:
        _chart(bars, how, since, until)
        render_table_panel(pd.DataFrame(rows, columns=["Index", "Its own growth", "The same money in it", "Would stand at", "You are ahead by", "You are"]), key="perf-index",
                           title="The same money in an index", context=f"{since:%d %b %Y} TO {until:%d %b %Y}".upper(), sign_color_cols={"You are ahead by"})
        st.caption("Every rupee you put in or took out, on its own day, as if it had gone into the index. These indices leave dividends out, while yours are counted, "
                   "so an index does a little better in life than here: a broad one by about 1% to 1.5% a year.")
    if silent:
        st.caption(f"{', '.join(silent)}: no history for these days, or its source did not answer.")


def _chart(bars: list[tuple[str, float | None]], how: str, since: date, until: date) -> None:
    import plotly.graph_objects as go_

    from ui.theme import chart_color, chart_layout, ink_muted, style_axes
    bars = [(n, v) for n, v in bars if v is not None][::-1]
    if not bars:
        return
    words = [percent(v) for _, v in bars]
    fig = go_.Figure(go_.Bar(y=[n for n, _ in bars], x=[v for _, v in bars], orientation="h", text=words, textposition="outside", cliponaxis=False,
                             marker_color=[chart_color("cyan") if n == "You" else chart_color("slate") for n, _ in bars], textfont=dict(size=11, color=ink_muted()),
                             customdata=words, hovertemplate="<b>%{y}</b><br>%{customdata}<extra></extra>"))
    fig.update_layout(**chart_layout(height=len(bars) * 34 + 46, show_legend=False, margin=dict(l=10, r=10, t=10, b=26)))
    style_axes(fig)
    low, high = min(0.0, *(v for _, v in bars)), max(0.0, *(v for _, v in bars))
    room = (high - low or 1) * 0.36
    fig.update_xaxes(range=[low - (room if low < 0 else 0), high + (room if high > 0 else 0)], ticksuffix="%", nticks=6)
    fig.update_yaxes(showgrid=False, zeroline=False)
    fig.update_layout(hovermode="closest")
    render_chart_panel(fig, key="perf-bars", title="Your return, and the same money in an index", context=f"{since:%d %b %Y} TO {until:%d %b %Y}".upper(),
                       meta="A YEAR" if how == "XIRR" else "OVER THE PERIOD")


def _parts(desk: Desk, at: Scope, some: list[pf.Piece], since: date, until: date, told: pf.Told, yearly: bool) -> None:
    by = st.segmented_control("By", pf.BY, default="Share", key="perf_by", label_visibility="collapsed") or "Share"
    rows = []
    for name, part in pf.gather(desk, some, by, told.kind).items():
        inner = pf.gather(desk, part, pf.INSIDE[by], told.kind)
        kids = [_cells(n, pf.together(p, since, until), yearly) for n, p in inner.items()] if by != "Share" or len(inner) > 1 else []
        rows.append({"id": str(part[0].asset) if by == "Share" else name, **_cells(name, pf.together(part, since, until), yearly), "plain": by != "Share", "kids": kids})
    rows.sort(key=lambda r: -r["sort"]["gain"])
    foot = _cells("Total", pf.together(some, since, until), yearly)
    with panel("perf-parts", f"By {by.lower()}", context=f"{since:%d %b %Y} TO {until:%d %b %Y}".upper(), meta=f"{len(rows)} line{'' if len(rows) == 1 else 's'}"):
        chosen = ledger_table(_COLUMNS, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key=f"perf_{by}", foot=foot, search="Search", empty="Nothing was held in these days.")
    if any(p.moves for p in some) and by in ("Share", "Portfolio"):
        st.caption("Shares that moved to another portfolio, or changed in a merger or demerger, count as taken out of one line and put into the other" +
                   (", at that day's price." if told.worth and since > min(p.first for p in some) else ", at what they cost."))
    if by == "Adviser" and not desk.advised():
        st.caption("No adviser is set yet. Settings, Advisers.")
    if st.button("Make it a report"):
        kept = {f"rep_{k}": st.session_state[f"perf_{k}"] for k in ("period", "from", "to", "under") if f"perf_{k}" in st.session_state}
        go("reports", report_group="Prime", report_Prime="Advanced performance snapshot", rep_by=by, **kept)
    if chosen and by == "Share" and chosen[1].isdigit():
        go("holdings", holding=int(chosen[1]), tab_share="Overview")


