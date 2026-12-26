"""What the ledger's screens share: the record, the choice in the rail, and how a save is asked for and reported."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import streamlit as st

from core.access import AccessError, Guard
from core.ledger import Desk, EntryError, Scope, text, today
from core.reports import indian
from core.schema import NewerRecord, migrate
from core.store import FileStore, GitHubStore, Record, StoreError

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


@st.cache_resource(show_spinner=False)
def _record(repo: str, file: str, _token: str) -> Record:
    from pathlib import Path
    return Record(FileStore(Path(file)) if file else GitHubStore(repo, _token), migrate)


@st.cache_resource(show_spinner=False)
def guard() -> Guard:
    return Guard()


def record() -> Record:
    """The one record of this server, opened. Raises ``StoreError`` when the store cannot be read."""
    s = _secret("store")
    rec = _record(str(s.get("repo", "")), str(s.get("file", "")), str(s.get("token", "")))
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


def count(v: Decimal) -> str:
    whole, _, part = text(v).partition(".")
    return indian(int(whole), 0) + (f".{part}" if part else "")


def tone(v: Decimal | float) -> int:
    return 0 if abs(v) < Decimal("0.005") else 1 if v > 0 else -1


def rate(part: Decimal, whole: Decimal) -> Decimal | None:
    return part / whole * 100 if whole else None


# ── saving ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def attempt(work: Callable[[], Any], done: str = "", *, rerun: bool = True) -> Any:
    """Save, and say in plain words whether it was saved. The page is drawn again only when it was."""
    try:
        with st.spinner("Saving"):
            out = work()
    except REFUSALS as e:
        st.error(str(e))
        return None
    if done:
        st.session_state["_said"] = done
    if rerun:
        st.rerun()
    return out if out is not None else True


def say() -> None:
    if done := st.session_state.pop("_said", None):
        st.toast(done, icon=":material/check:")


# ── what is chosen in the rail ───────────────────────────────────────────────────────────────────────────────────────
def scope(desk: Desk) -> Scope | None:
    """The portfolio, group, entity or family on screen; the first family when the last choice is gone."""
    now = st.session_state.get("scope")
    families = desk.families()
    if now:
        try:
            kind, key = now
            if kind == "family" and any(f["id"] == key for f in families) or desk.members(now):
                return now
        except AccessError:
            pass
    st.session_state["scope"] = ("family", families[0]["id"]) if families else None
    return st.session_state["scope"]


def scope_family(desk: Desk, at: Scope) -> int:
    kind, key = at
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
    family = scope_family(desk, at)
    if kind == "family":
        return next(f["name"] for f in desk.families() if f["id"] == key)
    return next(x["name"] for x in (desk.groups(family) if kind == "group" else desk.entities(family)) if x["id"] == key)


def frame(desk: Desk, at: Scope | None):
    """What is held, in the portfolio file's columns, for the pages that read it. Without quotes: those pages fetch their own."""
    import pandas as pd
    held = desk.holdings(at, {}) if at else []
    return pd.DataFrame([{"ASSET NAME": h.name, "SYMBOL": h.symbol, "QUANTITY": float(h.qty), "AVERAGE PRICE": float(h.average)} for h in held],
                        columns=["ASSET NAME", "SYMBOL", "QUANTITY", "AVERAGE PRICE"])


def writable(desk: Desk, right: str = "write") -> list[dict]:
    return [p for p in desk.portfolios() if desk.can(p["id"], right) and not p["locked"]]


def go(to: str, **state: Any) -> None:
    """Open another of the ledger's screens."""
    st.session_state.update(state)
    st.session_state["_go"] = to
    st.rerun()


# ── days ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def year_start(d: date) -> date:
    """The first day of the financial year."""
    return date(d.year if d.month >= 4 else d.year - 1, 4, 1)


def period(desk: Desk, at: Scope, key: str, left, right, start: str = "This financial year") -> tuple[date, date]:
    """Choose the days, as MProfit does; ``left`` and ``right`` hold the two dates when they are the reader's own."""
    now, first = today(), year_start(today())
    choices = {"This financial year": (first, now), "Last financial year": (date(first.year - 1, 4, 1), first - timedelta(days=1)),
               "All to date": (date(1950, 1, 1), now), "Own dates": None}
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=now)
    choices |= {f"{y}-{(y + 1) % 100:02d}": (date(y, 4, 1), date(y + 1, 3, 31)) for y in range(first.year - 2, year_start(begun).year - 1, -1)}
    pick = st.selectbox("Period", list(choices), index=list(choices).index(start), key=f"{key}_period")
    if choices[pick]:
        since, until = choices[pick]
        if pick == "All to date":
            since = begun
        return since, until
    # Neither box limits the other: a limit that moves would throw away what was chosen in it.
    days = [place.date_input(label, value=start_on, min_value=date(1950, 1, 1), max_value=now, key=f"{key}_{label.lower()}", format="DD/MM/YYYY")
            for place, label, start_on in ((left, "From", first), (right, "To", now))]
    return min(days), max(days)


@st.cache_data(show_spinner=False, max_entries=40, ttl=86400)
def exchange_day(d: date):
    from core import market
    return market.last_session(d)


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
        on, f = exchange_day(d)
    if on is None:
        exchange_day.clear()
        return {}, None
    by_symbol = {s: (c, p) for s, c, p in zip(f["SYMBOL"], f["CLOSE"], f["PREV"])}
    by_isin = {i: (c, p) for i, c, p in zip(f["ISIN"], f["CLOSE"], f["PREV"]) if i}
    from core import listing
    from views.portfolio import listed
    assets = list(desk.assets().values())
    meant = listing.match([a["name"] for a in assets if not a["symbol"]], listed())     # sold long ago, so never given a symbol
    out = {}
    for a in assets:
        symbol, isin = (a["symbol"], a["isin"]) if a["symbol"] else meant.get(a["name"], ("", ""))
        if got := by_isin.get(isin) or by_symbol.get(symbol):
            out[a["symbol"] or f"name:{a['name']}"] = got
    return out, on
