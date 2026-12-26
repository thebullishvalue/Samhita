"""Overview: what do we have, what changed, and what needs me? It fits one screen, and everything on it leads to where more is said."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from html import escape

import streamlit as st

from core.engine import ZERO
from core.ledger import Desk, Holding, Scope
from ui.components import panel, render_empty_state, render_kpi_strip
from ui.ledger_table import ledger_table
from views.common import NONE, a_year, count, go, money, percent, rate, rupees, scope_name, signed, title, today, tone, writable

_ACCOUNTS = [dict(k="name", label="Portfolio"), dict(k="value", label="Current value", num=True, keep=True, under="today"), dict(k="today", label="Today", num=True),
             dict(k="gain", label="Total gain", num=True), dict(k="xirr", label="XIRR", num=True)]
_LARGEST = [dict(k="name", label="Holding"), dict(k="part", label="Of the whole", num=True), dict(k="value", label="Current value", num=True, keep=True, under="today"),
            dict(k="today", label="Today", num=True), dict(k="gain", label="Unrealised gain", num=True)]
_MOVED = [dict(k="name", label="Holding"), dict(k="price", label="Price change", num=True, keep=True), dict(k="effect", label="Effect", num=True, keep=True)]
_SHOWN = 5


def _colour(v: Decimal | float) -> str:
    return {1: "success", -1: "danger", 0: "neutral"}[tone(v)]


def moved(held: list[Holding], n: int = _SHOWN) -> tuple[list[Holding], list[Holding]]:
    """The holdings that added most today in rupees, and those that took most."""
    some = sorted((h for h in held if tone(h.today)), key=lambda h: -h.today)
    return [h for h in some if h.today > 0][:n], [h for h in reversed(some) if h.today < 0][:n]


def needs(desk: Desk, at: Scope, held: list[Holding], waits: int = 0) -> list[tuple[str, str, dict]]:
    """What the record cannot settle alone and this user can: words, a button, and what it opens."""
    if at[0] == "strategy" or not writable(desk):
        return []
    out = []
    may, every = {p["id"] for p in writable(desk)}, desk.unmatched(at)
    shut = {(s["portfolio_id"], s["asset"]) for s in every if s["portfolio_id"] not in may}
    if lost := [s for s in every if s["portfolio_id"] in may]:
        n, names = len({(s["portfolio_id"], s["asset"]) for s in lost}), list(dict.fromkeys(s["asset"] for s in lost))     # counted as under To settle
        out.append((f"<strong>{n} share{'' if n == 1 else 's'} sold with too few held</strong>: {_some(names, n)}. What {'it' if n == 1 else 'they'} brought, "
                    f"₹{money(sum((s['proceeds'] for s in lost), ZERO), 0)}, is in no gain until the purchase{' is' if n == 1 else 's are'} entered."
                    + (f" {len(shut)} more {'is' if len(shut) == 1 else 'are'} in a portfolio that is locked, or that is not yours to change." if shut else ""),
                    "Settle", {"tab": "To settle"}))
    if blank := [h for h in held if h.source == "cost"]:
        one = len(blank) == 1
        out.append((f"<strong>{len(blank)} holding{'' if one else 's'} with no market price</strong>: {_some([h.name for h in blank])}. "
                    f"{'It stands' if one else 'They stand'} at cost, ₹{money(sum((h.cost for h in blank), ZERO), 0)}.",
                    "Set the price" if one else "See them", {"dialog": {"kind": "price", "asset": blank[0].asset}} if one else {"tab": "To settle"}))
    if waits:
        out.append((f"<strong>{waits:,} corporate action{'' if waits == 1 else 's'} to approve</strong>: dividends, bonuses, splits and the like that the exchange listed for what was held.",
                    "See it" if waits == 1 else "See them", {"tab": "Corporate actions"}))
    return out


def _some(names: list[str], n: int = 0) -> str:
    """The first two, and how many more; ``n``: of how many in all, when one name stands in several portfolios."""
    n = max(n, len(names))
    return ", ".join(escape(x) for x in names[:2]) + (f" and {n - 2} more" if n > 2 and len(names) > 1 else "")


def _need(rows: list[tuple[str, str, dict]]) -> None:
    if not rows:
        return
    with st.container(key="needs"):
        st.markdown('<div class="needs-head">Needs you</div>', unsafe_allow_html=True)
        for i, (words, press, what) in enumerate(rows):
            with st.container(key=f"need-{i}", horizontal=True, vertical_alignment="center", gap="small"):
                st.markdown(f'<div class="need">{words}</div>', unsafe_allow_html=True)
                if st.button(press, key=f"need_{i}"):
                    if "tab" in what:
                        go("update", what["tab"])
                    st.session_state["_dialog"] = what["dialog"]


def _open(pressed: tuple[str, str] | None) -> None:
    if pressed and pressed[1].isdigit():
        go("holdings", holding=int(pressed[1]), tab_share="Overview")


def _table(columns: list[dict], rows: list[dict], key: str, foot: dict | None = None, empty: str = "Nothing to show.") -> tuple[str, str] | None:
    return ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key=key, foot=foot, empty=empty)


def _today(h_today: Decimal, value: Decimal) -> list[str]:
    return [signed(h_today, 0), percent(rate(h_today, value - h_today))]


def _accounts(desk: Desk, at: Scope, quotes: dict, value: Decimal, change: Decimal, r: dict) -> None:
    rows = []
    for pid in desk.members(at):
        p, held = desk.portfolio(pid), desk.holdings(("portfolio", pid), quotes)
        worth, move = sum((h.value for h in held), ZERO), sum((h.today for h in held), ZERO)
        own = desk.returns(("portfolio", pid), worth)
        rows.append({"id": str(pid), "tone": {"today": tone(move), "gain": tone(own["gain"]), "xirr": tone(own["xirr"] or 0)},
                     "sort": {"value": float(worth), "today": float(move), "gain": float(own["gain"]), "xirr": own["xirr"] or 0},
                     "cells": {"name": [p["name"], f"{len(held)} holding{'' if len(held) == 1 else 's'}"], "value": money(worth, 0), "today": _today(move, worth) if held else NONE,
                               "gain": signed(own["gain"], 0), "xirr": NONE if own["xirr"] is None else a_year(own["xirr"] * 100)}})
    foot = {"tone": {"today": tone(change), "gain": tone(r["gain"]), "xirr": tone(r["xirr"] or 0)},
            "cells": {"name": "Together", "value": money(value, 0), "today": _today(change, value), "gain": signed(r["gain"], 0),
                      "xirr": NONE if r["xirr"] is None else a_year(r["xirr"] * 100)}}
    with panel("over-accounts", "Portfolios", meta="Choose one to see it alone"):
        pressed = _table(_ACCOUNTS, rows, "over_accounts", foot)
    if pressed and pressed[1].isdigit():
        st.session_state["scope"] = ("portfolio", int(pressed[1]))
        st.rerun()


def _largest(held: list[Holding], value: Decimal) -> None:
    top = sorted(held, key=lambda h: -h.value)[:_SHOWN]
    rows = [{"id": str(h.asset), "tone": {"today": tone(h.today), "gain": tone(h.gain)},
             "sort": {"part": float(h.value), "value": float(h.value), "today": float(h.today), "gain": float(h.gain)},
             "cells": {"name": [h.name, h.symbol], "part": f"{float(rate(h.value, value) or 0):.1f}%", "value": money(h.value, 0),
                       "today": _today(h.today, h.value) if h.prev is not None else NONE, "gain": [signed(h.gain, 0), percent(rate(h.gain, h.cost))]}} for h in top]
    with panel("over-largest", "Largest holdings", meta=f"{len(top)} of {len(held)}"):
        pressed = _table(_LARGEST, rows, "over_largest")
    _open(pressed)


def _moves(held: list[Holding], when: str) -> None:
    up, down = moved(held)
    if not up and not down:
        return
    n = [sum(1 for h in held if tone(h.today) == way) for way in (1, -1)]
    pressed = None
    with st.container(key="over-moved"):
        for place, name, some, all_ in zip(st.columns(2, gap="small"), ("Added most", "Took most"), (up, down), n):
            rows = [{"id": str(h.asset), "tone": {"price": tone(h.today), "effect": tone(h.today)},
                     "sort": {"price": float(rate(h.today, h.value - h.today) or 0), "effect": float(h.today)},
                     "cells": {"name": h.name, "price": percent(rate(h.today, h.value - h.today)), "effect": signed(h.today, 0)}} for h in some]
            with place, panel(f"over-{name.split()[0].lower()}", name, meta=f"{when} · {count(Decimal(all_))} {'up' if name.startswith('Added') else 'down'}"):
                pressed = _table(_MOVED, rows, f"over_{name.split()[0].lower()}", empty=f"Nothing {'rose' if name.startswith('Added') else 'fell'}.") or pressed
    _open(pressed)


def render(desk: Desk, at: Scope, quotes: dict, session: date | None, indices: dict[str, float], waits: int = 0) -> None:
    """``session``: the day the prices are of. ``indices``: name → today's change in per cent. ``waits``: corporate actions to approve."""
    name, held = escape(scope_name(desk, at)), desk.holdings(at, quotes)
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=None)
    if begun is None:
        title("Overview", f"Nothing is recorded for {name} yet.")
        may = at[0] != "strategy" and writable(desk, "import")
        render_empty_state("Begin with your transactions", "MProfit's transaction export, or a broker's trade file. What is held, what it cost and what it earned all follow from it."
                           if may else "What is held appears here once its transactions are entered.", eyebrow="Overview")
        if may and st.button("Import files", type="primary", key="begin"):
            go("update", "Trades")
        return
    value, cost, change = (sum((getattr(h, k) for h in held), ZERO) for k in ("value", "cost", "today"))
    r, priced = desk.returns(at, value), any(h.source == "market" for h in held)
    when = "Today" if session == today() else f"{session:%d %b}" if session else ""
    moves = rate(change, value - change)
    if not held:
        title("Overview", f"{name} holds nothing now.")
    else:
        said = "" if not priced or abs(change) < Decimal("0.5") else (
            f" It is {'up' if change > 0 else 'down'} ₹{money(abs(change), 0)}, {percent(moves)}, {'today' if when == 'Today' else 'as of the last close'}.")
        title("Overview", f"{name} is worth ₹{money(value, 0)}.{said}")
    beside = " · ".join(f"{k} {percent(v)}" for k, v in indices.items())
    render_kpi_strip([
        dict(label="Current value", value=f"₹{money(value, 0)}", subtext=f"Cost ₹{money(cost, 0)}" if held else "Nothing is held"),
        dict(label=when if when in ("", "Today") else f"Change on {when}", value=rupees(change) if priced else NONE, subtext=" · ".join(x for x in (percent(moves), beside) if x) if priced else "No prices",
             color_class=_colour(change) if priced else "neutral"),
        dict(label="Total gain", value=rupees(r["gain"]), subtext=f"Since {begun:%d %b %Y}, with dividends", color_class=_colour(r["gain"])),
        dict(label="XIRR", value=NONE if r["xirr"] is None else a_year(r["xirr"] * 100), subtext="A year, since the start", color_class=_colour(r["xirr"] or 0)),
    ], max_cols=4, key="kpi-overview")
    _need(needs(desk, at, held, waits))
    if len(desk.members(at)) > 1 and at[0] != "strategy":
        _accounts(desk, at, quotes, value, change, r)
    elif held:
        _largest(held, value)
    _moves(held, when)
