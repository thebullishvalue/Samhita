"""What the ledger's screens share: the record, whose portfolio is chosen, and how a save is asked for and reported."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from typing import Any

import streamlit as st

from core.access import AccessError, Guard
from core.ledger import Desk, EntryError, Scope, text, today
from core.reports import indian
from core.schema import NewerRecord, migrate
from core.store import FileStore, GitHubStore, Record, StoreError
from ui import usage

IST = timezone(timedelta(hours=5, minutes=30))
REFUSALS = (AccessError, EntryError, StoreError, NewerRecord)
#: Shown for figures that are not known.
NONE = "—"


def _secret(section: str) -> dict:
    try:
        return dict(st.secrets.get(section, {}))
    except Exception:                   # noqa: BLE001 — no secrets file at all
        return {}


def configured() -> bool:
    """Whether a private store is set. Until one is, Samhita shows the portfolio file, as before."""
    s = _secret("store")
    return bool(s.get("file") or (s.get("repo") and s.get("token")))


def setup_code() -> str:
    return str(_secret("store").get("setup_code") or "")


_opened: Record | None = None           # the one this loading of the app opened
_carried: list[tuple] = []              # what waited in the one before it
_shut = False                           # an update has put another loading in the place of this one


def take_over(before) -> None:
    """The app was updated: ``before`` is this module as it was. Its record is closed before another is opened, or a save there would not be seen here.
    What the old code made of the record or of a file is forgotten. Prices, closes and lists of shares are the exchange's, whichever code read them, and are kept."""
    from views import importing
    before._shut = True
    if (rec := getattr(before, "_opened", None)) is not None:
        _carried.extend(rec.close())
    for kept in (getattr(before, "_record", None), getattr(before, "_guard", None), _record, _guard, importing._is_trades, importing._opened, importing._by_price):
        if kept is not None:
            kept.clear()


@st.cache_resource(show_spinner=False)
def _record(repo: str, file: str, _token: str, code: int) -> Record:
    """``code``: which loading of the app opened it. A record opened by the code of before an update has its layout too, and is not used."""
    global _opened, _carried
    from pathlib import Path
    _opened = Record(FileStore(Path(file)) if file else GitHubStore(repo, _token), migrate)
    _opened.waiting, _carried = _carried, []
    return _opened


@st.cache_resource(show_spinner=False)
def _guard(code: int) -> Guard:
    return Guard()


def guard() -> Guard:
    return _guard(id(Guard))


def record() -> Record:
    """The one record of this server, opened. Raises ``StoreError`` when the store cannot be read."""
    if _shut:
        raise StoreError("Samhita was updated a moment ago. Reload the page.")
    s = _secret("store")
    rec = _record(str(s.get("repo", "")), str(s.get("file", "")), str(s.get("token", "")), id(migrate))
    rec.open()
    return rec


# ── money and numbers ────────────────────────────────────────────────────────────────────────────────────────────────
def money(v: Decimal | float | None, places: int = 2) -> str:
    return NONE if v is None else indian(v, places)


def signed(v: Decimal | float, places: int = 2) -> str:
    out = indian(v, places)
    return out if out.startswith("\u2212") or not any(c in "123456789" for c in out) else f"+{out}"


def rupees(v: Decimal | float) -> str:
    """A gain in whole rupees, its sign before the rupee's."""
    out = signed(v, 0)
    return f"{out[0]}₹{out[1:]}" if out[0] in "+\u2212" else f"₹{out}"


def when(stamp: str) -> str:
    """A stored moment, in India's time."""
    return f"{datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(IST):%d %b %Y %H:%M}"


def percent(v: float | Decimal | None) -> str:
    return NONE if v is None else f"{signed(v)}%"


def a_year(v: float | None) -> str:
    """A yearly rate, given as a percentage. A few days' gain can make one of many digits, which say nothing."""
    return ">10,000%" if v is not None and v > 10000 else percent(v)


def apart(options: Iterable, label: Callable[[Any], str], more: Callable[[Any], str] | None = None) -> Callable[[Any], str]:
    """Labels for a box to choose from, no two alike. The box knows a choice by its label, so of two that read the same it would always give the last:
    those are told apart by ``more``, and if that is the same too, by number."""
    options = list(options)
    words = [label(o) for o in options]
    if more:
        words = [f"{w} · {more(o)}" if words.count(w) > 1 else w for w, o in zip(words, options)]
    said = {repr(o): f"{w} ({words[:i].count(w) + 1})" if words.count(w) > 1 else w for i, (w, o) in enumerate(zip(words, options))}
    return lambda o: said.get(repr(o)) or label(o)


def count(v: Decimal) -> str:
    whole, _, part = text(v).partition(".")
    return indian(int(whole), 0) + (f".{part}" if part else "")


def tone(v: Decimal | float) -> int:
    return 0 if abs(v) < Decimal("0.005") else 1 if v > 0 else -1


def rate(part: Decimal, whole: Decimal) -> Decimal | None:
    return part / whole * 100 if whole else None


# ── saving ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def attempt(work: Callable[[], Any], done: str = "", *, rerun: bool = True, undo: Desk | None = None) -> Any:
    """Save, and say in plain words whether it was saved. The page is drawn again only when it was. ``undo``: the desk whose step can be taken back."""
    try:
        with st.spinner("Saving"):
            out = work()
    except REFUSALS as e:
        st.error(str(e))
        lost = isinstance(e, StoreError)       # a refusal for what was typed may name a share or a client: the log says only that there was one
        usage.event("save", "failed" if lost else "refused", done or "a change", why=str(e) if lost else "what was entered")
        return None
    usage.event("save", "ok", done or "a change")
    st.session_state.pop("_undo", None)
    if undo is not None and getattr(undo, "step", None):
        st.session_state["_undo"] = (undo.step, done, _stand())
    elif done:
        st.session_state["_said"] = done
    if rerun:
        st.rerun()
    return out if out is not None else True


def delete_box(words: str, say: str, work: Callable[[], Any], done: str, key: str, sure: str = "") -> None:
    """Folded away at the foot of a form: what goes with it is said before it can be pressed. ``sure``: the name to be typed first."""
    with st.expander(words):
        st.caption(say)
        typed = st.text_input("Type its name to confirm", key=key + "sure") if sure else ""
        if st.button("Delete", key=key + "delete", disabled=typed.strip() != sure):
            attempt(lambda: work() or True, done)


def _stand() -> tuple:
    return st.session_state.get("_place"), st.session_state.get("holding")


def undo(desk: Desk) -> None:
    """What was just done, with the way back, for as long as one stays on the page."""
    step, done, where = st.session_state.get("_undo") or (None, "", None)
    if step is None:
        return
    if where != _stand():
        st.session_state.pop("_undo")
        return
    with st.container(key="undo", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f'<span class="undo">{escape(done)}</span>', unsafe_allow_html=True)
        pressed = st.button("Undo", key="undo_step")
    if pressed:
        with st.container(key="undo-said"):
            attempt(lambda: desk.take_back(step, done), "Undone")


def say() -> None:
    if done := st.session_state.pop("_said", None):
        st.toast(done, icon=":material/check:")


# ── what is chosen in the header ─────────────────────────────────────────────────────────────────────────────────────
def scope(desk: Desk) -> Scope | None:
    """The portfolio, group, entity or family on screen; the first family when the last choice is gone."""
    now = st.session_state.get("scope")
    families = desk.families()
    if now:
        try:
            kind, key = now
            if kind == "family" and any(f["id"] == key for f in families) or kind == "strategy" and desk.strategy(key) or desk.members(now):
                return now
        except AccessError:
            pass
    st.session_state["scope"] = ("family", families[0]["id"]) if families else None
    return st.session_state["scope"]


def scope_family(desk: Desk, at: Scope) -> int:
    kind, key = at
    if kind == "strategy":
        return desk.strategy(key)["family_id"]
    if kind == "family":
        return key
    if kind == "portfolio":
        return desk.portfolio(key)["family_id"]
    for f in desk.families():
        if any(x["id"] == key for x in (desk.groups(f["id"]) if kind == "group" else desk.entities(f["id"]))):
            return f["id"]
    return desk.families()[0]["id"]


def scope_name(desk: Desk, at: Scope) -> str:
    kind, key = at
    if kind == "portfolio":
        return desk.portfolio(key)["name"]
    if kind == "strategy":
        return desk.strategy(key)["name"]
    family = scope_family(desk, at)
    if kind == "family":
        name = next(f["name"] for f in desk.families() if f["id"] == key)
        return name if desk.can_family(key, "read") else f"Part of {name}"      # someone who may see one account is not told that it is all
    return next(x["name"] for x in (desk.groups(family) if kind == "group" else desk.entities(family)) if x["id"] == key)


def frame(desk: Desk, at: Scope | None):
    """What is held, in the portfolio file's columns, for the pages that read it. Without quotes: those pages fetch their own."""
    import pandas as pd
    held = desk.holdings(at, {}) if at else []
    return pd.DataFrame([{"ASSET NAME": h.name, "SYMBOL": h.symbol, "QUANTITY": float(h.qty), "AVERAGE PRICE": float(h.average)} for h in held],
                        columns=["ASSET NAME", "SYMBOL", "QUANTITY", "AVERAGE PRICE"])


def writable(desk: Desk, right: str = "write") -> list[dict]:
    return [p for p in desk.portfolios() if desk.can(p["id"], right) and not p["locked"]]


#: The views within a place, and of an open share. The first is what it opens on.
TABS = {"share": ("Overview", "Transactions"), "performance": ("Return", "Attribution", "Risk"), "update": ("Trades", "Corporate actions", "Check with broker", "Unresolved"),
        "settings": ("Portfolios", "Brokers", "People", "Reports", "The record")}


def tab_now(place: str) -> str:
    now = st.session_state.get(f"tab_{place}")
    return now if now in TABS[place] else TABS[place][0]


def tabs(place: str, only: Iterable[str] | None = None) -> str:
    """The views of this place, the open one marked; ``only``: those this user may open. The choice outlives the page, as a widget's does not."""
    shown = [t for t in TABS[place] if only is None or t in only]
    now = tab_now(place) if tab_now(place) in shown else shown[0]
    st.session_state[f"tab_{place}"] = now
    n = st.session_state.get("_tab_n", 0)
    with st.container(key=f"tabs-{place}"):
        pick = st.segmented_control("View", shown, format_func=lambda t: t.removeprefix("The ").capitalize(), default=now, key=f"tabs_{place}_{now}_{n}", label_visibility="collapsed")
    if pick != now:                     # drawn anew under another name, so that pressing the open one does not leave none marked
        st.session_state[f"tab_{place}"], st.session_state["_tab_n"] = pick or now, n + 1
        st.rerun()
    return now


def unparted(said: str) -> str:
    """A day stays on one line: "28 Dec" ended one and "2026" began the next."""
    return re.sub(r"\b(\d\d) ([A-Z][a-z]{2}) (\d{4})\b", "\\1\u00a0\\2\u00a0\\3", said)


def title(name: str, answer: str = "") -> None:
    """The head of every page: its name, and one sentence in the record's own figures. ``answer`` is markup; names in it are escaped by the caller."""
    st.markdown(f'<div class="page-title"><h1>{escape(name)}</h1>{f"<p>{unparted(answer)}</p>" if answer else ""}</div>', unsafe_allow_html=True)


def dates_below(fig) -> None:
    """The one axis of days under a chart: the day first, and no upright rules. One stood at the left edge with no date to it, where the date had no room."""
    day = 86_400_000
    fig.update_xaxes(showgrid=False, tickformatstops=[dict(dtickrange=[None, 27 * day], value="%-d %b"), dict(dtickrange=[27 * day, "M11"], value="%b %Y"), dict(dtickrange=["M12", None], value="%Y")])
    fig.update_yaxes(showline=False)


@dataclass
class Card:
    """A panel being drawn. ``note``: what is to be known of what it holds, escaped; it closes the panel, and may be written once the rest is drawn."""
    note: str = ""


def n_of(n: int, one: str, many: str = "") -> str:
    """A count with its noun: a bare number at the head of a panel does not say what it counts."""
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def heading(name: str = "", *, context: str = "", meta: str = "", marks: Iterable[tuple[str, str, str]] = ()) -> str:
    """A panel's head as markup. ``marks``: the lines of its chart, each (name, colour, how it is drawn: solid, dash or dot)."""
    from ui.components import _phrases
    lines = "".join(f'<span class="mark-of"><i class="{how}" style="--of:{colour}"></i>{escape(what)}</span>' for what, colour, how in marks)
    return ('<div class="panel-hdr"><div class="ph-left">' + (f'<span class="ph-title">{escape(name)}</span>' if name else "") + (f'<span class="ph-marks">{lines}</span>' if lines else "") +
            (f'<span class="ph-context">{_phrases(context)}</span>' if context else "") + f'</div><div class="ph-right{" on" if meta else ""}">{f"<span>{escape(meta)}</span>" if meta else ""}</div></div>')


@contextmanager
def card(key: str, name: str = "", *, context: str = "", meta: str = "", marks: Iterable[tuple[str, str, str]] = (), actions: Callable[[], Any] | None = None, note: str = "") -> Iterator[Card]:
    """Every panel of these pages. What narrows or acts on it (``actions``) stands in its head, so it is found without reaching the end of
    a long table; what is to be known of it stands in its foot, inside the same frame."""
    from ui.components import _glue
    it = Card(note)
    with st.container(key=f"panel-{key}"):
        if actions:
            with st.container(key=f"panelrow-{key}"):
                if name or context or meta:
                    st.markdown(heading(name, context=context, meta=meta, marks=marks), unsafe_allow_html=True)
                actions()
        else:
            st.markdown(heading(name, context=context, meta=meta, marks=marks), unsafe_allow_html=True)
        yield it
        if it.note:
            st.markdown(f'<div class="card-note">{unparted(_glue(it.note))}</div>', unsafe_allow_html=True)


def plain_table(rows: list[dict[str, str]], key: str, *, tall: int = 360, fold: int = 700) -> None:
    """A few lines to read, not to press, in a frame of their own: what a file says, before it is brought in."""
    from ui.ledger_table import ledger_table
    heads = list(dict.fromkeys(h for r in rows for h in r))
    num = {h for h in heads if all(re.fullmatch(r"[₹−+\-]?[\d,]*\.?\d+%?|—|", str(r.get(h, "")).strip()) for r in rows)}
    columns = [dict(k=str(i), label=h, num=bool(i) and h in num, keep=i == len(heads) - 1) for i, h in enumerate(heads)]
    with st.container(key=f"plain-{key}"):
        ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": [
            {"id": str(n), "plain": True, "cells": {str(i): str(r.get(h, "")) for i, h in enumerate(heads)}} for n, r in enumerate(rows)]}], key=f"plain_{key}", fixed=True, tall=tall, fold=fold)


def family_box(desk: Desk, may: dict[int, str], key: str) -> int | None:
    """The family that a thing is made in: the one on screen, else asked for."""
    if len(may) == 1:
        return next(iter(may))
    at = st.session_state.get("scope") or ("", 0)
    now = scope_family(desk, at) if at[0] in ("family", "portfolio", "group", "strategy") else None      # of all of them, none is meant
    return st.selectbox("Family", list(may), index=list(may).index(now) if now in may else None, format_func=may.get, placeholder="Choose", key=key)


def nothing_yet(desk: Desk, at: Scope | None) -> None:
    """For any page about a portfolio, a group or a strategy that holds no transaction, or before there is any (None): why, and the button that fills it."""
    from ui.components import render_empty_state
    if at is None:
        if not desk.is_admin:
            return render_empty_state("Nothing is open to you yet", "Whoever added you chooses which portfolios you may see.")
        with st.container(key="empty"):
            render_empty_state("Nothing is recorded here yet", "Import MProfit's transaction export, or a broker's trade book, and its portfolio is made with it. "
                               "Or add a portfolio, and enter its trades by hand.")
            with st.container(key="begin-ways", horizontal=True):
                if st.button("Import files", type="primary", key="begin"):
                    go("update", "Trades")
                if st.button("Add a portfolio", key="add_portfolio"):
                    st.session_state["_dialog"] = {"kind": "set:portfolio"}
        return
    name = scope_name(desk, at)
    if at[0] == "strategy":
        may = desk.can_family(scope_family(desk, at), "write")
        with st.container(key="empty"):
            render_empty_state("Nothing belongs to it yet", "It shows the purchases and sales that are chosen for it, and the dividends, bonuses and splits that follow them."
                               if may else "It fills once whoever keeps this family chooses what belongs to it.", eyebrow=name)
            if may and st.button("Choose what belongs to it", type="primary", key="begin"):
                st.session_state["_dialog"] = {"kind": "set:lines", "id": at[1]}
        return
    may = bool(writable(desk, "import"))
    with st.container(key="empty"):
        render_empty_state("Nothing is recorded here yet", "Import MProfit's transaction export, or a broker's trade book; or press <strong>Add</strong> to enter one by hand. "
                           "What is held, what it cost and what it earned all follow from it." if may else "It fills once whoever keeps this portfolio enters its transactions.", eyebrow=name)
        if may and st.button("Import files", type="primary", key="begin"):
            go("update", "Trades")


def go(to: str, tab: str = "", **state: Any) -> None:
    """Open another place, at a tab of it."""
    st.session_state.update(state)
    if tab:
        st.session_state[f"tab_{to}"] = tab
    st.session_state["_go"] = to
    st.rerun()


def door(desk: Desk, to: str, words: str) -> None:
    """Where a problem changes a figure, the way to the section of Update that cures it: for those who may."""
    if writable(desk) and st.button(words, key="door"):
        go("update", to)


def quiet(desk: Desk, said: list[str], cure: str = "") -> None:
    """What changes the figures shown, in one line under them; ``cure``: the button's words, where *Unresolved* mends it."""
    if not said:
        return
    from ui.components import _glue
    with st.container(key="quiet", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f'<div class="quiet">{_glue(" ".join(said))}</div>', unsafe_allow_html=True)
        if cure and writable(desk) and st.button(cure, key="door", type="tertiary"):
            go("update", "Unresolved")


# ── days ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def year_start(d: date) -> date:
    """The first day of the financial year."""
    return date(d.year if d.month >= 4 else d.year - 1, 4, 1)


def preset(key: str, value: Any) -> None:
    """A widget's first value, given so that it can be set again from elsewhere: a saved setting, another page."""
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get("_kept", {}).get(key, value)


#: The lists of Holdings, the first of them open when nothing is said.
LISTS = ("Held", "Sold out", "All")

def settled(key: str, options: Sequence[str], first: str = "") -> str:
    """The choice of a row of buttons, made good before they are drawn. Pressing the open one again leaves none marked: it stays open."""
    s = st.session_state
    first = first or options[0]
    preset(key, first)
    if s[key] not in options:
        was = s.get("_marked", {}).get(key)
        s[key] = was if s[key] is None and was in options else first
    s["_marked"] = {**s.get("_marked", {}), key: s[key]}
    return s[key]


#: The choices that outlive their page: Streamlit forgets a widget's as soon as it is not drawn.
_KEPT = ("perf_", "rep_", "report_", "risk_", "reg_", "held_or_sold", "worth_window")


def keep() -> None:
    """Last thing on a page: remember what was chosen on it, for ``preset``."""
    s = st.session_state
    s["_kept"] = {**s.get("_kept", {}), **{k: s[k] for k in list(s) if str(k).startswith(_KEPT)}}


def forget(*keys: str) -> None:
    """Choices back to what they are at first."""
    for k in keys:
        st.session_state.pop(k, None)
        st.session_state.get("_kept", {}).pop(k, None)


def slug(words: str) -> str:
    """A name as it stands in an address."""
    return "-".join("".join(c if c.isalnum() else " " for c in words.lower()).split())


def own_days(key: str) -> bool:
    """Whether the days of ``period`` are the reader's own, before it is drawn: it then needs two boxes more."""
    return st.session_state.get(f"{key}_period", st.session_state.get("_kept", {}).get(f"{key}_period")) in ("Own dates", "own-dates")


def period(desk: Desk, at: Scope, key: str, left, right, start: str = "This financial year", more: bool = False, named: bool = False) -> tuple[date, date]:
    """Choose the days, as MProfit does; ``left`` and ``right`` hold the two dates when they are the reader's own. ``more``: months, calendar
    years, and the years up to today as well. ``named``: the boxes beside it have their names over them."""
    now, first = today(), year_start(today())
    choices = {"This financial year": (first, now), "Last financial year": (date(first.year - 1, 4, 1), first - timedelta(days=1)),
               "All to date": (date(1950, 1, 1), now), "Own dates": None}
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=now)
    if more:
        from core.tax import after
        month = date(now.year, now.month, 1)
        choices |= {"This month": (month, now), "Last month": (after(month, -1), month - timedelta(days=1)), "This calendar year": (date(now.year, 1, 1), now),
                    "Last calendar year": (date(now.year - 1, 1, 1), date(now.year - 1, 12, 31))}
        choices |= {name: (after(now, -n) + timedelta(days=1), now) for name, n in (("Last 3 months", 3), ("Last 1 year", 12), ("Last 2 years", 24),
                                                                                  ("Last 3 years", 36), ("Last 5 years", 60))}
    choices |= {f"{y}-{(y + 1) % 100:02d}": (date(y, 4, 1), date(y + 1, 3, 31)) for y in range(first.year - 2, year_start(begun).year - 1, -1)}
    preset(f"{key}_period", start)
    if (now_on := st.session_state[f"{key}_period"]) not in choices:       # as an address has it; or a year this portfolio does not have
        st.session_state[f"{key}_period"] = next((c for c in choices if slug(c) == now_on), start)
    own = own_days(key)                 # beside boxes that need a name each, it has its own; alone, what is chosen says it
    pick = st.selectbox("Period", list(choices), key=f"{key}_period", label_visibility="visible" if own or named else "collapsed")
    if choices[pick]:
        since, until = choices[pick]
        return (begun if pick == "All to date" else since), until
    # Neither box limits the other: a limit that moves would throw away what was chosen in it.
    for label, start_on in (("from", first), ("to", now)):
        preset(f"{key}_{label}", start_on)
    days = [place.date_input(label, min_value=date(1950, 1, 1), max_value=now, key=f"{key}_{label.lower()}", format="DD/MM/YYYY")
            for place, label in ((left, "From"), (right, "To"))]
    return min(days), max(days)


@st.cache_data(show_spinner=False, max_entries=40, ttl=86400)
def day_of(session: date | None) -> str:
    """What the last change in price is named after: a Sunday's "Today" was Friday's."""
    return "Today" if session in (None, today()) else f"On {session:%d %b}"


def dated(columns: list[dict], session: date | None) -> list[dict]:
    return [{**c, "label": day_of(session)} if c["k"] == "today" else c for c in columns]


def exchange_day(d: date):
    from core import market
    return market.last_session(d)


@st.cache_resource(show_spinner=False)
def _closes() -> dict:
    return {}


def closes(days: list[date]) -> dict:
    """Day → (its latest session, that session's closes). A past close never changes, so it is read once; one still to come is asked for again."""
    import sys
    from concurrent.futures import ThreadPoolExecutor
    from time import time

    from core import market
    kept, now = _closes(), today()
    wanted = [d for d in dict.fromkeys(days) if d not in kept or kept[d][2] < time()]

    def read(d: date):
        on, f = market.last_session(d)
        if on is None:
            return None
        f = f[["SYMBOL", "ISIN", "CLOSE", "PREV"]].copy()
        for c in ("SYMBOL", "ISIN"):    # the same words every day: kept once
            f[c] = [sys.intern(x) for x in f[c]]
        return on, f, time() + 3600 if on != d and (now - d).days < 6 else float("inf")
    with ThreadPoolExecutor(6) as pool:
        for d, got in zip(wanted, pool.map(read, wanted)):
            if got:
                kept[d] = got
    asked, out = set(days), {d: got[:2] for d in days if (got := kept.get(d))}
    for d in [d for d in list(kept) if d not in asked][:max(0, len(kept) - 300)]:       # another screen may be filling it too
        kept.pop(d, None)
    return out


@st.cache_data(show_spinner=False, max_entries=1, ttl=86400)
def symbol_changes() -> list[tuple[date, str, str]]:
    from core import actions
    out = actions.renamed()
    if not out:
        symbol_changes.clear()
    return out


def symbols_of(desk: Desk) -> dict[int, str]:
    """Each share's symbol as it is today; for one that was never given any, what its name certainly means on the exchange's list."""
    from core import actions, listing
    from views.portfolio import listed
    assets, df = desk.assets(), listed()
    meant = listing.match([a["name"] for a in assets.values() if not a["symbol"]], df)
    out = {k: s for k, a in assets.items() if (s := a["symbol"] or meant.get(a["name"], ("", ""))[0])}
    now, first = set(df["SYMBOL"]) if len(df) else set(), {}
    for p in desk.portfolios():
        for t in desk.txns(p["id"]):
            first[t.asset] = min(first.get(t.asset, t.date), t.date)
    name = actions.now_called(symbol_changes())
    return {k: s if s in now or k not in first else name(s, first[k]) for k, s in out.items()}


def tax_choice(desk: Desk, at: Scope, equity: bool, stripping: bool):
    """How each share is taxed, and its price on 31 January 2018 when one held here is old enough to need it."""
    from core import actions, tax
    from core.engine import FAIR_DAY
    from core.statements import Choice
    from views.portfolio import listed
    assets, df = desk.assets(), listed()
    index = dict(zip(df["SYMBOL"], df["INDEX"])) if len(df) else {}
    kinds = {k: tax.class_of(a["name"], a["isin"], index.get(a["symbol"], ""), a["tax"]) for k, a in assets.items()}
    fair: dict[int, Decimal] = {}
    if any((t.acquired or t.date) <= FAIR_DAY for p in desk.members(at) for t in desk.txns(p)):
        with st.spinner("Reading the prices of 31 January 2018"):
            _, day = exchange_day(FAIR_DAY)
        symbols = symbols_of(desk)
        by_hand = {k: p for k in assets for d, p in desk.prices(k) if d == FAIR_DAY}
        fair = tax.fair_prices([{**a, "symbol": symbols.get(k, "")} for k, a in assets.items()], day, actions.now_called(symbol_changes()), by_hand)
    return Choice(lambda a: kinds.get(a, "EQUITY"), fair.get, equity, stripping), kinds


def quotes_on(desk: Desk, at: Scope, d: date) -> tuple[dict[str, tuple[float, float]], date | None]:
    """The exchange's closing prices on a past day, as they were, so they agree with the quantities held then."""
    with st.spinner("Reading that day's prices"):
        got = Past(desk, [d])
        got.fill(desk, at, d)
    return got.quotes(d), got.on(d)


class Past:
    """The record's shares at the closes of past days, all read at once."""

    def __init__(self, desk: Desk, days: list[date]):
        from core import listing
        from views.portfolio import listed
        self.days = closes([d for d in days if d < today()])
        self._made: dict[date, dict] = {}
        self._assets = desk.assets()
        self._meant = listing.match([a["name"] for a in self._assets.values() if not a["symbol"]], listed())    # sold long ago, so never given a symbol

    def on(self, d: date) -> date | None:
        return self.days[d][0] if d in self.days else None

    @staticmethod
    def key(a: dict) -> str:
        return a["symbol"] or f"name:{a['name']}"

    def quotes(self, d: date) -> dict[str, tuple[float, float]]:
        if d not in self.days:
            return {}
        if d not in self._made:
            f = self.days[d][1]
            by_symbol = {s: (c, p) for s, c, p in zip(f["SYMBOL"], f["CLOSE"], f["PREV"])}
            by_isin = {i: (c, p) for i, c, p in zip(f["ISIN"], f["CLOSE"], f["PREV"]) if i}
            by_issuer: dict[str, tuple | None] = {}     # one that has since changed both its symbol and, in a split, its ISIN
            for i, cp in by_isin.items():
                if k := self.issuer(i):
                    by_issuer[k] = None if k in by_issuer else cp
            out = {}
            for a in self._assets.values():
                symbol, isin = (a["symbol"], a["isin"]) if a["symbol"] else self._meant.get(a["name"], ("", ""))
                if got := by_isin.get(isin) or by_symbol.get(symbol) or by_issuer.get(self.issuer(isin)):
                    out[self.key(a)] = got
            self._made[d] = out
        return self._made[d]

    @staticmethod
    def issuer(isin: str) -> str:
        """The part of an ordinary share's ISIN that a split or a new name leaves as it was."""
        return isin[:9] if isin.startswith("INE") and isin[7:9] == "01" else ""

    def fill(self, desk: Desk, at: Scope, d: date) -> None:
        """A share that did not trade on the day stands at its last close of the week before, as the exchange itself has it."""
        if d not in self.days:
            return
        got, want = self.quotes(d), []
        places = desk.members(at)
        held = {a for p in places for a, (qty, _) in desk.book(p, d).holdings().items() if qty}
        if all(self.key(self._assets[k]) in got for k in held):
            return
        changed: dict[int, date] = {}       # a close from before a split or bonus is not this share's price any more
        for p in places:
            for t in desk.txns(p):
                if t.kind in ("SPLIT", "BONUS") and t.date <= d:
                    changed[t.asset] = max(changed.get(t.asset, t.date), t.date)
        for k in held:
            a = self._assets[k]
            symbol, isin = (a["symbol"], a["isin"]) if a["symbol"] else self._meant.get(a["name"], ("", ""))
            if symbol and self.key(a) not in got:
                want.append((self.key(a), symbol, isin, changed.get(k, date.min)))
        if not want:
            return
        before = [self.days[d][0] - timedelta(days=n) for n in range(1, 8)]
        for on, f in closes(before).values():
            for key, symbol, isin, since in want:
                if key not in got and on >= since and len(row := f[(f["SYMBOL"] == symbol) | ((f["ISIN"] == isin) & (isin != ""))]):
                    got[key] = (float(row["CLOSE"].iloc[0]), float(row["CLOSE"].iloc[0]))


# ── earnings ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False, max_entries=16, ttl=1800)
def _index(symbol: str, day: date):
    from core import indices
    got = indices.history(symbol)
    return (got.days, got.close) if got else None


def measure(desk: Desk, what: str):
    """An index or a blend, with its history; None when that could not be read."""
    from core.indices import Index
    from core.performance import Measure
    parts = []
    for symbol, weight in desk.weights(what).items():
        got = _index(symbol, today())
        if got is None:
            _index.clear(symbol, today())
            return None
        parts.append((Index(*got), float(weight) / 100))
    return Measure(desk.measures()[what], tuple(parts)) if parts else None


#: How the kinds of asset are named where they are read, not taxed.
def kinds(desk: Desk) -> dict[int, str]:
    """Share → what kind of thing it is, in the same words on every page."""
    from core.kinds import kind_of
    from views.portfolio import listed
    df = listed()
    index = dict(zip(df["SYMBOL"], df["INDEX"])) if len(df) else {}
    return {k: kind_of(a["name"], a["isin"], index.get(a["symbol"], ""), a["tax"]) for k, a in desk.assets().items()}


def teller(desk: Desk, at: Scope, quotes: dict, days: list[date], what: str = "", **how):
    """What core/performance.py asks for: holdings and prices on these days, the kinds of asset, and the index ``what``."""
    from core.performance import Told
    assets = desk.assets()
    moved = {t.date for p in desk.members(at) for t in desk.txns(p) if t.kind in ("TRANSFER_IN", "TRANSFER_OUT", "MERGER", "DEMERGER")}
    first, last = min(days, default=today()), max(days, default=today())
    with st.spinner("Reading the prices of those days"):
        past = Past(desk, [*days, *(d for d in moved if first < d <= last)])
    made: dict[date, list] = {}
    # What stands at cost today for want of a symbol stands at cost on the days before as well: a market price then
    # and its cost now made a gain of the difference.
    bare = {past.key(a) for h in desk.holdings(at, quotes) if h.source == "cost" and not (a := assets[h.asset])["symbol"]} if last >= today() else set()

    def quoted(d: date) -> dict:
        return {k: v for k, v in past.quotes(d).items() if k not in bare}

    def held(d: date) -> list:
        if d not in made:
            if d < today():
                past.fill(desk, at, d)
            made[d] = desk.holdings(at, quotes) if d >= today() else desk.holdings(at, quoted(d), d)
        return made[d]

    def worth(asset: int, d: date) -> Decimal | None:
        got = (quotes if d >= today() else quoted(d)).get(past.key(assets[asset]))
        return Decimal(str(got[0])) if got and got[0] == got[0] else None
    return Told(held, worth, kinds(desk).get, measure(desk, what) if what else None, unread=[d for d in days if d < today() and past.on(d) is None], **how)


def unread(days: list[date]) -> list[dict]:
    """What is said when the exchange's prices of a day could not be had: the returns are then wrong, not merely rough."""
    return [{"kind": "warning", "title": "Prices missing", "body": f"The exchange's prices for {', '.join(f'{d:%d %b %Y}' for d in days[:4])}"
             f"{' and other days' if len(days) > 4 else ''} could not be read, so everything stands at cost there and these returns are not right. "
             "Try again in a minute."}] if days else []


def shares_changed(desk: Desk, at: Scope) -> dict[str, list[tuple[date, float]]]:
    """Symbol → its splits and bonuses on record, each as new shares for one old: for closes whose source has not allowed for them."""
    assets, out = desk.assets(), {}
    for p in desk.members(at):
        for t in desk.txns(p):
            if t.kind == "SPLIT" and t.ratio:
                ratio = float(t.ratio)
            elif t.kind == "BONUS" and (had := desk.book(p, t.date - timedelta(days=1)).held(t.asset)[0]):
                ratio = float((had + t.qty) / had)
            else:
                continue
            some = out.setdefault(assets[t.asset]["symbol"], [])
            if all(d != t.date for d, _ in some):
                some.append((t.date, ratio))
    return out


def unpriced(told, days: list[date]) -> list[str]:
    """Shares that stand at cost on one of these days, for want of a price."""
    return sorted({h.name for d in days for h in told.held(d) if h.source == "cost" and d not in told.unread}, key=str.casefold)
