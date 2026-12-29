"""Update: is the record complete and right? Four sections, each saying where it stands, open in any order.

The last, *Unresolved*, gathers what the record cannot decide alone: one line each, what it costs to leave it, and a button that opens the form filled in.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from html import escape

import streamlit as st

from core.engine import ZERO
from core.ledger import Desk
from ui.components import render_empty_state, render_notice_rail
from ui.ledger_table import ledger_table
from views import actions, importing, reconcile
from views.common import TABS, attempt, card, count, go, money, n_of, nothing_yet, tab_now, title, unparted, writable
from views.portfolio import JOIN_NOTE, _md, join, listed

TRADES, ACTIONS, CHECK, SETTLE = TABS["update"]


@dataclass
class Line:
    """One thing to settle."""
    id: str
    group: str
    name: str
    place: str
    say: str
    press: str
    do: dict
    day: date | None = None
    left: Decimal = ZERO                             # what is out of the gains until it is settled
    skip: tuple[str, int, str] | None = None        # (what, portfolio, mark) when it can be said to be right as it is


SALES, BLANK, TWICE, AGAIN, ODD, BROKER = ("Sold, without a matching purchase", "No symbol or price", "One share, two names", "Perhaps entered twice", "Amounts that do not add up",
                                           "Not as the broker has it")


# ── what there is to settle ──────────────────────────────────────────────────────────────────────────────────────────
def _sales(desk: Desk, places: dict[int, str]) -> list[Line]:
    """Sales with nothing behind them, one line for each share of a portfolio: one purchase mends them all."""
    by: dict[tuple[int, str], list[dict]] = defaultdict(list)
    for pid in places:
        for s in desk.unmatched(("portfolio", pid)):
            by[pid, s["asset"]].append(s)
    out = []
    for (pid, name), some in sorted(by.items(), key=lambda x: -sum(s["proceeds"] for s in x[1])):      # the costliest to leave comes first
        first, qty, got = min(s["date"] for s in some), sum((s["qty"] for s in some), ZERO), sum((s["proceeds"] for s in some), ZERO)
        n = len({s["date"] for s in some})
        went = "were sold" if all(s["kind"] == "SELL" for s in some) else "went out"
        had = any(t.asset == some[0]["asset_id"] and t.date <= first and t.kind not in ("SELL", "DIVIDEND", "DISTRIBUTION") for t in desk.txns(pid))
        when = f"on {first:%d %b %Y}" if n == 1 else f"on {n} days from {first:%d %b %Y}"
        out.append(Line(f"sale|{pid}|{name}", SALES, name, places[pid],
                        f"{count(qty)} {f'more {went} than held' if had else went.removeprefix('were ')} {when}", "Enter purchase",
                        {"kind": "missing", "pid": pid, "asset": name, "qty": qty, "by": first}, first, got))
    return out


def _blank(desk: Desk, places: dict[int, str], quotes: dict) -> list[Line]:
    """What is held and has no price. While no price at all can be read, only those with no symbol are told."""
    held: dict[int, list] = defaultdict(list)
    for pid in places:
        for h in desk.holdings(("portfolio", pid), quotes):
            if h.source == "cost" and (quotes or not h.symbol):
                held[h.asset].append((pid, h))
    out = []
    for aid, some in held.items():
        h, cost = some[0][1], sum((x.cost for _, x in some), ZERO)
        where = places[some[0][0]] + (f" and {len(some) - 1} more" if len(some) > 1 else "")
        out.append(Line(f"blank|{aid}", BLANK, h.name, where, f"It stands at what was paid, ₹{money(cost, 0)}." + (
            " With its symbol, its price and its dividends are found by themselves." if not h.symbol else f" The market gives none for {h.symbol}."),
            "Give symbol" if not h.symbol else "Set price", {"kind": "share" if not h.symbol else "price", "asset": aid}))
    return sorted(out, key=lambda x: x.name.casefold())


def _twice(desk: Desk) -> list[Line]:
    if not (desk.is_admin or all(desk.can(p, "write") for p in desk.rights())):
        return []
    return [Line(f"twin|{drop['id']}", TWICE, drop["name"], "", f"It has the same symbol or ISIN as {keep['name']}, so each shows only a part of what is held.", "Join them",
                 {"kind": "join", "drop": drop["id"], "keep": keep["id"]}) for keep, drop in desk.twins(listed())]


def _again(desk: Desk, places: dict[int, str]) -> list[Line]:
    out = []
    for r in desk.repeated(places):
        what = (f"dividend of ₹{money(r['amount'])}" if r["kind"] == "DIVIDEND" else
                f"{'purchase' if r['kind'] == 'BUY' else 'sale'} of {count(r['qty'])} at ₹{money(r['price'])}")
        times = "twice" if r["times"] == 2 else f"{r['times']} times"
        out.append(Line(f"again|{r['id']}", AGAIN, r["asset"], places[r["portfolio_id"]], f"The {what} on {r['date']:%d %b %Y} is here {times}. Look at the contract note before you delete one.",
                        "Delete one", {"kind": "delete", "txn": r["id"], "at": ("portfolio", r["portfolio_id"])}, r["date"], skip=("again", r["portfolio_id"], r["mark"])))
    return out


def _doubled(desk: Desk, places: dict[int, str]) -> list[Line]:
    return [Line(f"doubled|{pid}|{late['id']}", AGAIN, late["name"], places[pid], f"{n_of(n, 'day')} of its trades {'is' if n == 1 else 'are'} here under {old['name']} too, in the same quantities and for the same amounts, so they "
                 "count twice. Undo the later file in the import history, and bring it in again: the two are now known to be one.", "See the files", {"to": "trades"})
            for pid, late, old, n in desk.doubled(places)]


def _odd(desk: Desk, places: dict[int, str]) -> list[Line]:
    return [Line(f"odd|{r['id']}", ODD, r["asset"], places[r["portfolio_id"]],
                 f"{'Bought' if r['kind'] == 'BUY' else 'Sold'} {r['date']:%d %b %Y}: {count(r['qty'])} at ₹{money(r['price'])} would be ₹{money(r['due'], 0)}, and ₹{money(r['amount'], 0)} is entered.",
                 "Look", {"kind": "edit", "txn": r["id"], "at": ("portfolio", r["portfolio_id"])}, r["date"], skip=("amount", r["portfolio_id"], r["mark"])) for r in desk.odd(places)]


def _broker(desk: Desk, places: dict[int, str]) -> list[Line]:
    return [Line(f"check|{pid}", BROKER, places[pid], f"on {c['day']:%d %b %Y}", f"{len(c['off'])} of {len(c['lines'])} shares differ from the broker's statement.", "See them", {"to": "check"})
            for pid, c in reconcile.checks(desk).items() if pid in places and c["off"]]


def to_settle(desk: Desk, quotes: dict) -> list[Line]:
    places = {p["id"]: p["name"] for p in writable(desk)}
    if not places:
        return []
    still = desk._memo(("settle", tuple(places), len(listed())), lambda: (_sales(desk, places), _twice(desk), [*_doubled(desk, places), *_again(desk, places)], _odd(desk, places), _broker(desk, places)))
    return [*still[0], *_blank(desk, places, quotes), *still[1], *still[2], *still[3], *still[4]]


# ── where each section stands ────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class State:
    lines: list[Line] = field(default_factory=list)
    found: actions.Found | None = None
    said: dict[str, str] = field(default_factory=dict)

    @property
    def approve(self) -> int:
        return len(self.found.new) + len(self.found.hand) if self.found else 0

    def approve_in(self, pids: list[int]) -> int:
        return sum(d.portfolio in pids for d in [*self.found.new, *self.found.hand]) if self.found else 0

    @property
    def waits(self) -> int:
        """The number in the rail: what waits to be approved and to be settled, and nothing else."""
        return self.approve + len(self.lines)


def state(desk: Desk, quotes: dict) -> State:
    """Read from the record; the exchange's lists are never waited for here."""
    places = writable(desk)
    s = State()
    into = {p["id"] for p in [*places, *writable(desk, "import")]}          # one may bring in trades where nothing else may be changed
    last = max((t.date for p in into for t in desk.txns(p) if t.kind in ("BUY", "SELL")), default=None)
    any_ = any(desk.txns(p) for p in into)
    s.said[TRADES] = f"In up to {last:%d %b %Y}" if last else "Some are in" if any_ else "None yet"
    if not any_ or not places:
        s.said |= {ACTIONS: "", CHECK: "", SETTLE: ""}
        return s
    s.found, s.lines = actions.waiting(desk), to_settle(desk, quotes)
    s.said[ACTIONS] = "To be looked up" if s.found is None else f"{s.approve:,} to approve" if s.approve else "None waits"
    mine = {p["id"] for p in places if desk.txns(p["id"])}
    got = {pid: c for pid, c in reconcile.checks(desk).items() if pid in mine}
    if off := sum(len(c["off"]) for c in got.values()):
        s.said[CHECK] = f"{off:,} differ{'s' if off == 1 else ''}"
    elif got:
        s.said[CHECK] = f"Matched on {min(c['day'] for c in got.values()):%d %b %Y}" if len(got) == len(mine) else f"{len(got)} of {len(mine)} matched"
    else:
        s.said[CHECK] = "Not checked yet"
    s.said[SETTLE] = f"{len(s.lines):,} to resolve" if s.lines else "Nothing to resolve"
    return s


def _sentence(s: State) -> str:
    if not s.said.get(SETTLE):
        return f"Trades are in up to {s.said[TRADES][9:]}." if s.said[TRADES].startswith("In up to ") else "Some trades are in." if s.said[TRADES] != "None yet" else "Begin with the trades. What is held, what it cost and what it earned all follow from them."
    begin = f"Trades are {s.said[TRADES][0].lower()}{s.said[TRADES][1:]}. " if s.said[TRADES].startswith("In") else ""
    parts = [f"{s.approve:,} corporate action{'' if s.approve == 1 else 's'} to approve"] * bool(s.approve) + [f"{len(s.lines):,} thing{'' if len(s.lines) == 1 else 's'} to resolve"] * bool(s.lines)
    if parts:
        return begin + f"There {'is' if s.waits == 1 else 'are'} {' and '.join(parts)}."
    return begin + ("Corporate actions are to be looked up." if s.found is None else "Nothing waits: the record is up to date.")


def _sections(s: State, open_: str, may: list[str]) -> None:
    def choose(t: str) -> None:
        st.session_state["tab_update"] = t
        st.session_state.pop("ca_view", None)
    if len(may) < 2:
        return
    with st.container(key="sections", horizontal=True, gap=None):
        for n, t in enumerate(TABS["update"], 1):
            if t not in may:
                continue
            waits = t == ACTIONS and s.approve or t == SETTLE and s.lines
            with st.container(key=f"section-{n}{'-on' if t == open_ else ''}{'-waits' if waits else ''}"):
                st.button(f"{t} :gray[{unparted(s.said.get(t) or ' ')}]", key=f"section_{n}", type="tertiary", width="stretch", on_click=choose, args=(t,))


def render(desk: Desk, quotes: dict) -> None:
    may = [t for t in TABS["update"] if (desk.is_admin or writable(desk, "import") if t == TRADES else writable(desk))]
    if not may:
        title("Update")
        if not desk.portfolios():
            return nothing_yet(desk, None)
        render_empty_state("Nothing to update here", "You may read these portfolios. Whoever keeps them brings them up to date.", eyebrow="Update")
        return
    now = tab_now("update") if tab_now("update") in may else may[0]
    st.session_state["tab_update"] = now
    for t, said in ((TRADES, "_after"), (ACTIONS, "_ca_last")):
        if now != t:
            st.session_state.pop(said, None)        # what a section just did is told there, once
    if now == ACTIONS:                  # looked up first, so that its heading and the page say the same
        head = st.container()
        with st.container(key="section-page"):
            actions.render(desk)
        with head:
            _head(desk, quotes, now, may)
        return
    _head(desk, quotes, now, may)
    if now == TRADES:
        importing.render(desk)
    elif now == CHECK:
        reconcile.render(desk)
    else:
        _settle(desk, quotes)


def _head(desk: Desk, quotes: dict, now: str, may: list[str]) -> None:
    s = state(desk, quotes)
    title("Update", _sentence(s))
    _sections(s, now, may)


# ── to settle ────────────────────────────────────────────────────────────────────────────────────────────────────────
_COLUMNS = [dict(k="name", label="Item"), dict(k="say", label="Details", lead=True, wrap=True), dict(k="left", label="Left out of gains", num=True, lead=True), dict(k="do", label="", act=True, keep=True)]
#: As many shares sold short on one day have one cause, not one each.
_MANY = 5
_MENU = [dict(id="do", label="Look"), dict(id="skip", label="It is right as it is", when="skip")]


def _settle(desk: Desk, quotes: dict) -> None:
    lines = to_settle(desk, quotes)
    shut = [p["name"] for p in desk.portfolios() if p["locked"] and desk.can(p["id"], "write")]
    unseen = f"Not looked through, because {'it is' if len(shut) == 1 else 'they are'} locked: {escape(', '.join(shut))}." if shut else ""

    def unlock() -> None:
        if st.button("Unlock in Settings", key="door"):
            go("settings", "Portfolios")
    if not lines:
        found = actions.waiting(desk)
        waits = found and (found.new or found.hand)
        render_empty_state("Nothing to resolve", f"{n_of(len(found.new) + len(found.hand), 'corporate action still waits', 'corporate actions still wait')} to be approved." if waits else
                           ("The record is up to date." if found else "Look up the corporate actions, and the record is up to date.") + (f" {unseen}" if shut else ""), eyebrow="Unresolved")
        with st.container(key="settled-row", horizontal=True, gap="small"):
            if st.button("Corporate actions" if waits or not found else "See the overview", type="primary", key="settled"):
                go("update", ACTIONS) if waits or not found else go("overview")
            if shut:
                unlock()
        return
    alike = Counter((x.do["pid"], x.place, x.day) for x in lines if x.group == SALES)
    if some := [(place, day, n) for (_, place, day), n in alike.most_common() if n >= _MANY]:
        render_notice_rail([{"kind": "info", "title": "Possible common cause", "body": f"In {escape(place)}, {n} different shares were sold on {day:%d %b %Y} without a matching purchase. "
                             "So many on one day most often means that a day or more of purchases was not brought in, or that some were entered under another portfolio. Look for those before entering each by hand."} for place, day, n in some[:3]])
    groups = []
    for g in dict.fromkeys(x.group for x in lines):
        some = [x for x in lines if x.group == g]
        groups.append({"id": g, "label": g, "cells": {"name": [g, n_of(len(some), "item")], "left": money(lost, 0) if (lost := sum((x.left for x in some), ZERO)) else ""}, "rows": [
            {"id": x.id, "plain": True, "when": x.say + (f". ₹{money(x.left, 0)} is left out of the gains." if x.left else ""), "find": f"{x.name} {x.place}", "nomenu": not x.skip, "can": ["skip"] if x.skip else [],
             "sort": {"left": float(x.left)}, "cells": {"name": [x.name, x.place], "say": x.say, "left": money(x.left, 0) if x.left else "", "do": x.press}} for x in some]})
    with card("settle", "Items to resolve", actions=unlock if shut else None, note=unseen) as it:
        pressed = ledger_table(_COLUMNS, groups, key="settle", menu=_MENU, search="Search these" if len(lines) > 12 else "", tall=700)
        if any(x.group == SALES for x in lines) and (found := actions.waiting(desk)) and any(d.kind in ("BONUS", "SPLIT") for d in found.new):
            it.note = " ".join(filter(None, ["Bonuses or splits wait to be approved. They may be what was sold: approve them first.", unseen]))
    line = next((x for x in lines if pressed and x.id == pressed[1]), None)
    if line and pressed[0] == "skip" and line.skip:
        attempt(lambda: desk.set_let_be(line.skip[0], [line.skip[1:]]) or True, "It is left as it is")
    elif line:
        reconcile.follow(line.do)


# ── the forms ────────────────────────────────────────────────────────────────────────────────────────────────────────
@st.dialog("Join two names")
def join_form(desk: Desk, drop: int, keep: int) -> None:
    assets = desk.assets()
    if drop not in assets or keep not in assets:
        st.info("They are joined already.")
        return
    st.markdown(f"{_md(assets[drop]['name'])} → **{_md(assets[keep]['name'])}**")
    st.caption(JOIN_NOTE)
    if st.button("Join them", type="primary", width="stretch"):
        attempt(lambda: join(desk, drop, keep) or True, "Shares joined")


def undo_form(desk: Desk, what: str, key: int) -> None:
    st.dialog("Undo this import" if what == "import" else "Undo these entries")(_undo_form)(desk, what, key)


def _undo_form(desk: Desk, what: str, key: int) -> None:
    rows = desk.imports() if what == "import" else desk.tasks()
    r = next((r for r in rows if r["id"] == key and not r["undone_at"]), None)
    if r is None:
        st.info("That was already undone.")
        return
    st.markdown(f"**{r['added']:,}** transaction{'' if r['added'] == 1 else 's'} from {_md(r['file'] if what == 'import' else r['what'])}"
                + (f", in {_md(r['portfolio'])}" if what == "import" else "") + ".")
    st.caption("What you have changed in them since goes too. The file can be brought in again." if what == "import" else "Those the exchange listed are found again, and wait to be approved.")
    if odd := desk.stranded(desk.brought("import" if what == "import" else "task", key)):
        st.warning(_md(odd))
    if st.button("Undo", type="primary", width="stretch"):
        st.session_state.pop("_after", None)
        attempt(lambda: desk.undo_import(key) if what == "import" else desk.undo_task(key), "Undone")


def rail_number(desk: Desk, quotes: dict) -> int:
    return state(desk, quotes).waits if writable(desk) else 0
