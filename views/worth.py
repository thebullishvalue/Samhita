"""The value of a portfolio over the years, beside what was invested in it: Overview's one chart."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from html import escape
from time import time

import streamlit as st

from core.engine import ZERO
from core.ledger import Desk, Scope
from core.performance import Stood, history
from ui.components import _glue
from views.common import NONE, Past, closes, dates_below, heading, money, today

#: Name → how many years back; None is from the first day of the record.
WINDOWS = {"1Y": 1, "3Y": 3, "5Y": 5, "MAX": None}
_HEIGHT = 260
#: How many days are asked for at once, so that a click in between is not kept waiting.
_AT_ONCE = 12


def _back(d: date, years: int) -> date:
    return d.replace(year=d.year - years, day=28) if (d.month, d.day) == (2, 29) else d.replace(year=d.year - years)


def points(begun: date, session: date, years: int | None) -> tuple[list[date], str]:
    """The past days that are read, and what they are called: each day of a young record, week ends of a year, month ends of more.

    They are the same days tomorrow, so what was read once serves on."""
    since = begun if years is None else max(begun, _back(session, years))
    span = (session - since).days
    if span <= 60:
        some, name = [d for n in range(span) if (d := since + timedelta(days=n)).weekday() < 5], "daily closes"
    elif span <= 370:
        first = since + timedelta(days=(4 - since.weekday()) % 7)
        some, name = [first + timedelta(days=7 * n) for n in range((session - first).days // 7 + 1)], "week-end closes"
    else:
        some, name, y, m = [], "month-end closes", since.year, since.month
        while (end := date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)) < session:
            some.append(end)
            y, m = y + m // 12, m % 12 + 1
    if since == begun and begun < session:
        some = [begun, *some]
    return sorted({d for d in some if since <= d < session}), name


@st.cache_resource(show_spinner=False)
def _silent() -> dict[date, float]:
    """Days the exchange did not answer for, and until when they are not asked for again."""
    return {}


def _read(days: list[date], told: Callable[[int], None]) -> set[date]:
    """Have these days' closes at hand; the days that could not be read."""
    silent, got = _silent(), set()
    asked = [d for d in days if silent.get(d, 0) < time()]
    for i in range(0, len(asked), _AT_ONCE):
        got |= set(closes(asked[i:i + _AT_ONCE]))
        told(min(i + _AT_ONCE, len(asked)))
    if left := [d for d in asked if d not in got]:      # one more time: a day is often missed only because many were asked for
        got |= set(closes(left))
    silent |= {d: time() + 600 for d in left if d not in got}
    return set(days) - got


def _worth(desk: Desk, at: Scope, days: list[date], bare: frozenset[int], missing: frozenset[date]) -> list[Stood]:
    """``bare``: what stands at cost now for want of a symbol, and so on the days before too, or a gain would be made of it.
    ``missing``: days with no prices; only what was invested is known of them."""
    def work() -> list[Stood]:
        past, assets = Past(desk, days), desk.assets()

        def close(a: int, d: date) -> Decimal | None:
            got = None if a in bare else past.quotes(d).get(past.key(assets[a]))
            return Decimal(str(got[0])) if got and got[0] == got[0] else None
        return history(desk, at, days, close)
    return desk._memo(("worth", at, tuple(days), bare, missing), work)


def render(desk: Desk, at: Scope, begun: date, session: date | None, held: list) -> None:
    """``session``: the day the prices shown on the page are of, none when they could not be read. ``held``: what is held now."""
    from ui.theme import PLOTLY_CONFIG, fix_hover_formats
    end = session or today()
    offered = [w for w, y in WINDOWS.items() if y is None or begun < _back(end, y)]
    now = st.session_state.get("_worth", "1Y" if held else offered[-1])       # with nothing held now, the years it was
    now = now if now in offered else offered[0]
    if len(points(begun, end, None)[0]) < 2:
        return
    with st.container(key="panel-over-worth"):
        with st.container(key="panelrow-over-worth"):
            head = st.empty()
            if len(offered) > 1:
                now = st.segmented_control("Period", offered, default=now, key="worth_window", label_visibility="collapsed") or now
                st.session_state["_worth"] = now
        slot = st.empty()
        days, name = points(begun, end, WINDOWS[now])

        def reading(n: int) -> None:
            slot.markdown(f'<div class="panel-state worth-wait">Reading past prices, {n} of {len(days)} days</div>', unsafe_allow_html=True)

        def titled(context: str, marks=()) -> None:
            head.markdown(heading("Portfolio value", context=context, marks=marks), unsafe_allow_html=True)
        titled(name)
        reading(0)
        missing = _read(days, reading)
        bare = frozenset(h.asset for h in held if h.source == "cost" and not h.symbol)
        some = list(_worth(desk, at, days, bare, frozenset(missing)))
        if session or not held:
            days.append(end)
            some.append(Stood(end, sum((h.value for h in held), ZERO), sum((h.cost for h in held), ZERO), {h.asset: h.cost for h in held if h.source == "cost"}))
        if len(some) - len(missing) < 2:
            slot.markdown('<div class="panel-state">The exchange\'s past prices could not be read. They are asked for again in ten minutes.</div>', unsafe_allow_html=True)
            return
        if not any(x.value or x.cost for x in some):
            slot.markdown(f'<div class="panel-state">Nothing was held in this time.{" MAX shows the time before it." if now != offered[-1] else ""}</div>', unsafe_allow_html=True)
            return
        fig, unit = figure(some, missing)
        titled(f"{unit} · {name}", [(t.name, t.line.color, t.line.dash or "solid") for t in fig.data])
        fix_hover_formats(fig)
        slot.plotly_chart(fig, width="stretch", key=f"chart-over-worth-{now}", config=PLOTLY_CONFIG)
        if said := _said(desk, [x for x in some if x.day not in missing], len(missing)):
            st.markdown(f'<div class="card-note">{_glue(said)}</div>', unsafe_allow_html=True)


def _said(desk: Desk, some: list[Stood], missing: int) -> str:
    """What the lines are without: days not read, and what stood at cost where it was much of a day's value."""
    said = []
    if missing:
        said.append(f"The exchange's prices of {missing} day{'' if missing == 1 else 's'} could not be read, so the value has a gap there.")
    if some := [x for x in some if x.value and sum(x.at_cost.values(), ZERO) / x.value > Decimal("0.05")]:
        most: dict[int, Decimal] = {}
        for x in some:
            for a, cost in x.at_cost.items():
                most[a] = max(most.get(a, ZERO), cost)
        names = [desk.assets()[a]["name"] for a in sorted(most, key=lambda a: -most[a])]
        who = f"{escape(names[0])}{'' if len(names) == 1 else f' and {escape(names[1])}' if len(names) == 2 else f' and {len(names) - 1} more'}"
        said.append(f"{who} stand{'s' if len(names) == 1 else ''} at cost on days without a price.")
    return " ".join(said)


def _alone(v: list, i: int) -> bool:
    """A point with a gap on each side has no line to be seen by."""
    return v[i] is not None and all(not 0 <= j < len(v) or v[j] is None for j in (i - 1, i + 1))


def figure(some: list[Stood], missing: set[date]):
    """The two lines, and what the upright axis is in. The value has a gap on the days ``missing``."""
    import plotly.graph_objects as go_

    from ui.theme import chart_color, chart_layout, style_axes
    top = max(float(max(x.value, x.cost)) for x in some)
    size, unit = next(((n, u) for n, u in ((1e7, "₹ crore"), (1e5, "₹ lakh"), (1e3, "₹ thousand")) if top >= 2 * n), (1, "₹"))
    fig = go_.Figure()
    for name, what, look in (("Value", "value", dict(color=chart_color("accent"), width=2)), ("Invested", "cost", dict(color=chart_color("slate"), width=1.6, dash="dash"))):
        v = [None if what == "value" and x.day in missing else getattr(x, what) for x in some]
        fig.add_trace(go_.Scatter(x=[x.day for x in some], y=[None if n is None else float(n) / size for n in v], name=name, mode="lines+markers", line=look, connectgaps=False,
                                  marker=dict(size=[6 if _alone(v, i) else 0 for i in range(len(v))], color=look["color"], line=dict(width=0)),
                                  customdata=[NONE if n is None else f"₹{money(n, 0)}" for n in v], hovertemplate="%{customdata}<extra>%{fullData.name}</extra>"))
    fig.update_layout(**chart_layout(height=_HEIGHT, show_legend=False, margin=dict(l=16, r=16, t=12, b=30)))
    style_axes(fig)
    fig.update_yaxes(side="right", tickformat=",.6~g", nticks=6)
    dates_below(fig)
    fig.update_xaxes(hoverformat="%-d %b %Y", range=[some[0].day, some[-1].day])
    return fig, unit
