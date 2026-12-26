"""Holdings, Allocation: what is the money made of, and how much rides on any one thing?"""

from __future__ import annotations

from decimal import Decimal
from html import escape

import streamlit as st

from core import allocation as al
from core.engine import ZERO
from core.ledger import Desk, Holding, Scope
from ui.components import panel
from ui.ledger_table import ledger_table
from views.common import money, scope_name, title

_COLUMNS = [dict(k="name", label="Made of"), dict(k="bar", label="", bar=True), dict(k="part", label="Of the value", num=True, keep=True), dict(k="paid", label="Of the cost", num=True),
            dict(k="value", label="Current value", num=True, keep=True)]
#: From here a single company is named: its own fortunes then move the whole. And below it, a holding hardly does.
_LARGE, _SMALL = 10, 1


def _told(desk: Desk) -> tuple[dict[int, str], dict[int, str]]:
    """Share → its kind; and fund → the index it follows."""
    from views.portfolio import listed
    df = listed()
    index = dict(zip(df["SYMBOL"], df["INDEX"])) if len(df) else {}
    kinds = {k: al.kind_of(a["name"], a["isin"], index.get(a["symbol"], ""), a["tax"]) for k, a in desk.assets().items()}
    return kinds, {k: al.follows(a["name"], index.get(a["symbol"], "")) for k, a in desk.assets().items() if kinds[k] != al.COMPANY}


def _sums(held: list[Holding]) -> tuple[Decimal, Decimal]:
    return sum((h.value for h in held), ZERO), sum((h.cost for h in held), ZERO)


def _said(part: float) -> str:
    return f"{part:.0f}%" if part >= 1 else "under 1%"


def head(desk: Desk, at: Scope, held: list[Holding]) -> None:
    kinds, _ = _told(desk)
    value, cost = _sums(held)
    parts = al.gather([(kinds[h.asset], h) for h in held])
    words = [f"{n}% in {p.name.lower()}" if n else f"under 1% in {p.name.lower()}" for p, n in zip(parts, al.whole([p.of(value, cost)[0] for p in parts]))]
    title("Holdings", f"{escape(scope_name(desk, at))} has " + (f"everything in {parts[0].name.lower()}." if len(parts) == 1 else f"{', '.join(words[:-1])} and {words[-1]}."))


def facts(desk: Desk, held: list[Holding], kinds: dict[int, str], index: dict[int, str]) -> list[tuple[str, int]]:
    """What stands out: words, and the share they are about, or 0."""
    value, cost = _sums(held)
    order, out = sorted(held, key=lambda h: -h.value), []
    share = lambda hs: _said(float(sum(h.value for h in hs) / value * 100)) if value else "0%"      # noqa: E731
    for h in order:
        now, paid = al.Part(h.name, h.value, h.cost).of(value, cost)
        if kinds[h.asset] != al.COMPANY or now < _LARGE:
            continue
        words = f"<strong>{escape(h.name)}</strong>, a single company, is {now:.0f}% of the value. It was {_said(paid)} of the cost."
        if len(h.parts) > 1:
            most = max(h.parts, key=lambda p: p.value)
            words += f" {escape(desk.portfolio(most.portfolio)['name'])} holds {float(most.value / h.value * 100):.0f}% of it."
        elif h.parts and len({p.portfolio for x in held for p in x.parts}) > 1:
            words += f" All of it is with {escape(desk.portfolio(h.parts[0].portfolio)['name'])}."
        out.append((words, h.asset))
    if same := al.alike(held, index):
        out.append(("<strong>More than one fund follows the same index</strong>: " + "; ".join(
            f"{escape(name)}, {len(hs)} funds, {share(hs)}" for name, hs in same[:4]) + (f"; and {len(same) - 4} more" if len(same) > 4 else "") + ".", 0))
    if len(order) > 10:
        out.append((f"<strong>The five largest are {share(order[:5])}</strong> of the value, and the ten largest {share(order[:10])}. The other {len(order) - 10} share the rest.", 0))
    tiny = [h for h in order if value and h.value / value * 100 < _SMALL]
    if len(tiny) > 2:
        out.append((f"<strong>{len(tiny)} holdings are each under {_SMALL}%</strong>, and {share(tiny)} together.", 0))
    return out


def _stands_out(rows: list[tuple[str, int]]) -> None:
    if not rows:
        return
    with st.container(key="stands-out"):
        st.markdown('<div class="needs-head">What stands out</div>', unsafe_allow_html=True)
        for i, (words, asset) in enumerate(rows):
            with st.container(key=f"need-out-{i}", horizontal=True, vertical_alignment="center", gap="small"):
                st.markdown(f'<div class="need">{words}</div>', unsafe_allow_html=True)
                if asset and st.button("Open", key=f"out_{asset}"):
                    _open(asset)


def _open(asset: int) -> None:
    st.session_state["holding"], st.session_state["tab_share"] = asset, "Transactions"
    st.rerun()


def _row(p: al.Part, value: Decimal, cost: Decimal, scale: float) -> dict:
    now, paid = p.of(value, cost)
    return {"id": str(p.asset or p.name), "bar": now / scale * 100, "sort": {"part": now, "paid": paid, "value": float(p.value)}, "find": f"{p.name} {p.symbol}",
            "cells": {"name": [p.name, p.symbol] if p.symbol else p.name, "part": f"{now:.1f}%", "paid": f"{paid:.1f}%", "value": money(p.value, 0)}}


def render(desk: Desk, at: Scope, held: list[Holding]) -> None:
    kinds, index = _told(desk)
    value, cost = _sums(held)
    own = [p for h in held for p in h.parts]
    under = {"Kind": lambda: [(kinds[h.asset], h) for h in held], "Holding": lambda: [("", h) for h in held]}
    if len({p.portfolio for p in own}) > 1:
        under["Portfolio"] = lambda: [(desk.portfolio(p.portfolio)["name"], p) for p in own]
        if len({desk.portfolio(p.portfolio)["entity"] for p in own}) > 1:
            under["Person"] = lambda: [(desk.portfolio(p.portfolio)["entity"] or "No person set", p) for p in own]
    if st.session_state.get("made_by") not in under:            # a portfolio alone has no portfolios to compare
        st.session_state.pop("made_by", None)
    by = st.segmented_control("Look by", list(under), default="Kind", key="made_by", label_visibility="collapsed") or "Kind"
    parts = al.gather(under[by]())
    scale = max((p.of(value, cost)[0] for p in (parts if by != "Holding" else parts[0].inside)), default=0) or 1
    groups = []
    for p in parts:
        rows = [_row(x, value, cost, scale) for x in p.inside]
        if by == "Holding":
            groups.append({"id": "all", "label": "", "cells": {}, "rows": rows})
            continue
        made = _row(p, value, cost, scale)
        made["cells"]["name"] = [p.name, f"{len(rows)} holding{'' if len(rows) == 1 else 's'}"]
        groups.append({**made, "label": p.name, "rows": rows, "closed": len(parts) > 1})
    with panel("made-of", f"By {by.lower()}", context=scope_name(desk, at).upper(), meta="Largest first"):
        pressed = ledger_table(_COLUMNS, groups, key=f"made_{by}", search="Search holdings",
                               foot={"cells": {"name": "Net worth", "part": "100%", "paid": "100%", "value": money(value, 0)}})
    st.caption("Of the cost: its part of what everything held now cost. Where its part of the value is larger, it has done better than the rest.")
    _stands_out(facts(desk, held, kinds, index))
    if pressed and pressed[1].isdigit():
        _open(int(pressed[1]))
