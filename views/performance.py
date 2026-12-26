"""Performance: any period's opening value, money in and out, income and gain; the return beside the indices; and what each part brought."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from html import escape

import streamlit as st

from core import indices
from core import performance as pf
from core.engine import ZERO
from core.ledger import Desk, Scope
from ui.components import panel, render_empty_state, render_kpi_strip, render_notice_rail
from ui.ledger_table import ledger_table
from views.common import (NONE, a_year, go, measure, money, percent, period, preset, quiet, rupees, scope_family, scope_name, signed, teller, today, title, tone, unpriced, unread)

_MOST = 5
_COLUMNS = [dict(k="name", label="Name"), dict(k="opening", label="Opening value", num=True), dict(k="inflow", label="Put in", num=True),
            dict(k="outflow", label="Taken out", num=True), dict(k="income", label="Income", num=True), dict(k="gain", label="Gain", num=True, keep=True),
            dict(k="rate", label="Return", num=True), dict(k="closing", label="Closing value", num=True)]


def _colour(v: float | Decimal | None) -> str:
    return "neutral" if v is None else {1: "success", -1: "danger", 0: "neutral"}[tone(v)]


def _cells(name: str, x: pf.Line, yearly: bool) -> dict:
    rate, how = x.rate(yearly)
    cells = {"name": name, "opening": money(x.opening), "inflow": money(x.inflow), "outflow": money(x.outflow), "income": money(x.income),
             "gain": [signed(x.gain), percent(x.percent)], "rate": [a_year(rate) if how == "XIRR" else percent(rate), how if rate is not None else ""], "closing": money(x.closing)}
    sort = {k: float(getattr(x, k)) for k in ("opening", "inflow", "outflow", "income", "gain", "closing")} | {"rate": rate if rate is not None else -1e9}
    return {"cells": cells, "sort": sort, "tone": {"gain": tone(x.gain), "rate": tone(rate or 0)}}


def _chosen(desk: Desk, at: Scope) -> list[str]:
    """The indices set beside: this portfolio's benchmark first, unless the reader chose others."""
    names, first = desk.measures(), desk.benchmark(at, scope_family(desk, at))
    key = f"perf_beside_{first}"
    preset(key, list(dict.fromkeys([first, indices.FIRST, "^BSESN", "^CRSLDX"])))
    if any(k not in names for k in st.session_state[key]):              # a blend since deleted
        st.session_state[key] = [k for k in st.session_state[key] if k in names]
    st.session_state[key] = list(st.session_state[key])                 # its box is drawn further down the page, and only there
    return st.session_state[key]


def render(desk: Desk, at: Scope, quotes: dict, bar, view: str) -> None:
    """``bar``: where the page's title goes, above its tabs. What it says is known only when the figures are. ``view``: the open tab."""
    name = scope_name(desk, at)
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=None)
    if begun is None:
        with bar:
            title("Performance")
        render_empty_state("Nothing is recorded here yet", "Give it purchases and sales from the list of transactions." if at[0] == "strategy" else
                           "Performance is worked out from the transactions. Import or enter them first.", eyebrow=name)
        return
    with st.container(key="perf-controls"):
        a, b, c, d, e = st.columns([1.5, 1.1, 1.1, 1.3, 1.2], vertical_alignment="bottom")
    with a:
        since, until = period(desk, at, "perf", b, c, "All to date", more=True)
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
    preset("perf_under", "Absolute")
    if view != "Return" or x.days < 365:        # where any rate shown can be of less than a year
        d.selectbox("Returns under a year", list(pf.UNDER), key="perf_under", help="Three good months read as a yearly rate promise a year like them, so "
                    "a short period is told as it is, unless you ask.")
    yearly = pf.UNDER[st.session_state["perf_under"]]
    by = st.session_state.get("perf_by") or "Share"
    if some and e.button("Save as report", icon=":material/description:", key="save_report", width="stretch", help="These days, as a report to keep or send"):
        kept = {f"rep_{k}": st.session_state[f"perf_{k}"] for k in ("period", "from", "to", "under") if f"perf_{k}" in st.session_state}
        go("reports", report="Advanced performance snapshot", rep_by=by if view != "Return" else "Share", **kept)
    between = f"from {since:%d %b %Y} to {until:%d %b %Y}"
    if told.unread:
        render_notice_rail(unread(told.unread))
    if view == "Return":
        rate, how = x.rate(yearly)
        with bar:
            said = "neither gained nor lost" if not tone(x.gain) else f"{'gained' if x.gain > 0 else 'lost'} ₹{money(abs(x.gain), 0)}"
            rated = "" if rate is None else f", {a_year(rate)} a year (XIRR)" if how == "XIRR" else f", {percent(rate)} over the period"
            title("Performance", f"{escape(name)} {said} {between}{rated}. This is your money, on its own days.")
        _return(desk, at, x, since, until, begun, yearly, _notes(desk, at, told, days, since, until))
    else:
        _parts(desk, at, some, since, until, told, yearly, bar, between, _notes(desk, at, told, days, since, until))


def _notes(desk: Desk, at: Scope, told: pf.Told, days: list[date], since: date, until: date) -> tuple[list[str], str]:
    """What these figures are without, and the button to where it is mended."""
    said, cure = [], ""
    if lost := [s for s in desk.unmatched(at) if since <= s["date"] <= until]:
        said.append(f"₹{money(sum((s['proceeds'] for s in lost), ZERO), 0)} from sales with no purchase {'in this strategy' if at[0] == 'strategy' else 'on record'} is left out: "
                    "without its cost it would read as pure profit.")
        cure = "Settle them" if at[0] != "strategy" else ""
    if blank := unpriced(told, days):
        said.append(f"{len(blank)} with no price on one of these days stand{'s' if len(blank) == 1 else ''} at cost.")
    return said, cure


def _return(desk: Desk, at: Scope, x: pf.Line, since: date, until: date, begun: date, yearly: bool, notes: tuple[list[str], str]) -> None:
    """What was earned, how it came about, and the same money in an index."""
    rate, how = x.rate(yearly)
    chosen = _chosen(desk, at)
    lines, silent = _beside(desk, x, since, until, chosen, yearly)
    first = lines[0] if lines else None
    render_kpi_strip([
        dict(label="Total gain", value=rupees(x.gain), subtext=f"{percent(x.percent)} of the money put in", color_class=_colour(x.gain)),
        dict(label="Return", value=a_year(rate), subtext="A year (XIRR)" if how == "XIRR" else "Over the period, not a year", color_class=_colour(rate)),
        dict(label=f"Against {first[0]}", value=rupees(first[4]), subtext=f"It gave the same money {a_year(first[2]) if how == 'XIRR' else percent(first[2])}", color_class=_colour(first[4]))
        if first else dict(label="Against an index", value=NONE, subtext="None could be read" if silent else "None is chosen"),
        dict(label="Realised gain", value=rupees(x.realised), subtext="On what was sold", color_class=_colour(x.realised)),
    ], max_cols=4, key="kpi-performance")
    quiet(desk, *notes)
    left, right = st.columns([1, 1.45], gap="small")
    context = f"{since:%d %b %Y} TO {until:%d %b %Y}".upper()
    with left, panel("perf-walk", "How it came about", context=context):
        _walk(x, since, until, begun)
    with right:
        def choose() -> None:
            with st.popover("Choose indices"):
                st.multiselect("Set beside", list(desk.measures()), format_func=desk.measures().get, max_selections=_MOST, key=f"perf_beside_{desk.benchmark(at, scope_family(desk, at))}",
                               placeholder="Up to five indices or blends", help="Which is this portfolio's own benchmark is chosen under Settings, Benchmarks. Blends are made there too.")
        with panel("perf-index", "The same money in an index", context=context, actions=choose):
            _indices(x, lines, rate, how)
        said = f" {', '.join(silent)}: no history for these days, or its source did not answer." if silent else ""
        if lines or said:
            st.caption(("Every rupee put in or taken out, on its own day, as if it had gone into the index. An index leaves out its dividends, about 1% to 1.5% a year for a broad one; "
                        "yours are counted." if lines else "") + said)


def _walk(x: pf.Line, since: date, until: date, begun: date) -> None:
    """From what stood at the start to what stands at the end."""
    rows = [("Stood at the start", f"Close of {since - timedelta(days=1):%d %b %Y}" if since > begun else f"The record begins on {begun:%d %b %Y}", x.opening, 0),
            ("Put in", "Purchases, with charges", x.inflow, 1), ("Taken out", "Sales, after charges", -x.outflow, 1), ("Paid to you", "Dividends, before tax", -x.income, 1),
            ("Gained" if x.gain >= 0 else "Lost", "Realised, still held, and dividends", x.gain, 1)]
    ledger_table([dict(k="name", label=""), dict(k="amount", label="", num=True, keep=True)],
                 [{"id": "all", "label": "", "cells": {}, "rows": [{"id": n, "plain": True, "tone": {"amount": tone(v) if n in ("Gained", "Lost") else 0},
                                                                    "cells": {"name": [n, why], "amount": signed(v, 0) if sign and v else money(v, 0)}} for n, why, v, sign in rows]}],
                 key="perf_walk", fixed=True, fold=0, foot={"cells": {"name": "Stands now" if until >= today() else f"Stood on {until:%d %b %Y}", "amount": f"₹{money(x.closing, 0)}"}})


def _beside(desk: Desk, x: pf.Line, since: date, until: date, chosen: list[str], yearly: bool) -> tuple[list[tuple], list[str]]:
    """(index, its own growth, what it gave the same money, what that would stand at, how far ahead we are) for each; and those that said nothing."""
    if not chosen or not x.cash:
        return [], []
    how, names, lines, silent = x.rate(yearly)[1], desk.measures(), [], []
    with st.spinner("Reading the indices"):
        got = {k: measure(desk, k) for k in chosen}
    for k in chosen:
        m = got[k]
        other = pf.same_money(x, m) if m else None
        if other is None:
            silent.append(names[k])
            continue
        own = pf.growth(m, since, until)
        lines.append((names[k], NONE if own is None else percent(own[0]) + (" a year" if own[1] else ""), other.xirr if how == "XIRR" else other.percent, other.closing, x.closing - other.closing))
    return lines, silent


def _indices(x: pf.Line, lines: list[tuple], rate: float | None, how: str) -> None:
    say = a_year if how == "XIRR" else percent
    most = max((v for v in (rate, *(n[2] for n in lines)) if v is not None and v > 0), default=0)
    bar = (lambda v: None if v is None or not most else max(0.0, v / most))
    rows = [{"id": "you", "plain": True, "strong": True, "tone": {"rate": tone(rate or 0)}, "bar": {"rate": bar(rate)},
             "cells": {"name": "Your money", "rate": say(rate), "ahead": ["", money(x.closing, 0)]}}]
    rows += [{"id": n, "plain": True, "tone": {"rate": tone(v or 0), "ahead": tone(ahead)}, "dim": True, "bar": {"rate": bar(v)},
              "cells": {"name": [n, f"Itself {own}" if own != NONE else ""], "rate": say(v), "ahead": [signed(ahead, 0), money(stands, 0)]}} for n, own, v, stands, ahead in lines]
    ledger_table([dict(k="name", label="In"), dict(k="rate", label="Return", sub="A year (XIRR)" if how == "XIRR" else "Over the period", num=True, keep=True),
                  dict(k="ahead", label="You are ahead by", sub="It would stand at", num=True, keep=True)],
                 [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="perf_index", fixed=True)


def _parts(desk: Desk, at: Scope, some: list[pf.Piece], since: date, until: date, told: pf.Told, yearly: bool, bar, between: str, notes: tuple[list[str], str]) -> None:
    """The same gain, divided."""
    places = [desk.portfolio(p) for p in desk.members(at)]
    ways = [b for b in pf.BY if (b != "Portfolio" or len(places) > 1) and (b != "Person" or len({p["entity"] for p in places}) > 1) and (b != "Adviser" or desk.advised())]
    preset("perf_by", "Share")
    if st.session_state["perf_by"] not in ways:
        st.session_state["perf_by"] = "Share"
    by = st.segmented_control("By", ways, key="perf_by", label_visibility="collapsed") or "Share"
    rows = []
    for name, part in pf.gather(desk, some, by, told.kind).items():
        inner = pf.gather(desk, part, pf.INSIDE[by], told.kind)
        kids = [_cells(n, pf.together(p, since, until), yearly) for n, p in inner.items()] if by != "Share" or len(inner) > 1 else []
        rows.append({"id": str(part[0].asset) if by == "Share" else name, **_cells(name, pf.together(part, since, until), yearly), "plain": by != "Share", "kids": kids})
    rows.sort(key=lambda r: -r["sort"]["gain"])
    with bar:
        title("Performance", _told(rows, between))
    quiet(desk, *notes)
    foot = _cells("Total", pf.together(some, since, until), yearly)
    with panel("perf-parts", f"By {by.lower()}", context=f"{since:%d %b %Y} TO {until:%d %b %Y}".upper(), meta=f"{len(rows)} line{'' if len(rows) == 1 else 's'}"):
        chosen = ledger_table([c for c in _COLUMNS if c["k"] != "opening" or any(r["sort"]["opening"] for r in rows)], [{"id": "all", "label": "", "cells": {}, "rows": rows}], key=f"perf_{by}", foot=foot, search="Search" if len(rows) > 12 else "",
                              empty="Nothing was held in these days.")
    if any(p.moves for p in some) and by in ("Share", "Portfolio"):
        st.caption("Shares that moved to another portfolio, or changed in a merger or demerger, count as taken out of one line and put into the other" +
                   (", at that day's price." if told.worth and since > min(p.first for p in some) else ", at what they cost."))
    if chosen and by == "Share" and chosen[1].isdigit():
        go("holdings", holding=int(chosen[1]), tab_share="Overview")


def _told(rows: list[dict], between: str) -> str:
    """Which brought the most, and which cost the most; ``rows`` from the best to the worst."""
    up, down = [r for r in rows if tone(r["sort"]["gain"]) > 0], [r for r in rows if tone(r["sort"]["gain"]) < 0]
    said = [f"{escape(r['cells']['name'])} {word} the most, ₹{money(abs(r['sort']['gain']), 0)}" for some, r, word in
            ((up, up[0] if up else None, "brought"), (down, down[-1] if down else None, "cost")) if some]
    return (f"{'; '.join(said)}, {between}. " if said else "") + (f"{len(up)} gained and {len(down)} lost." if len(rows) > 1 else "")
