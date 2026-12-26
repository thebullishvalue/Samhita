"""What the ledger's screens share: the record, the choice in the rail, and how a save is asked for and reported."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import streamlit as st

from core.access import AccessError, Guard
from core.ledger import Desk, EntryError, Scope, text
from core.reports import indian
from core.schema import NewerRecord, migrate
from core.store import FileStore, GitHubStore, Record, StoreError

IST = timezone(timedelta(hours=5, minutes=30))
REFUSALS = (AccessError, EntryError, StoreError, NewerRecord)
#: Shown for figures that are not known.
NONE = "—"


def today() -> date:
    return datetime.now(IST).date()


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
