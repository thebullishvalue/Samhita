"""Check with broker: what the broker says is held, beside what the record works out.

What the broker said is kept, and set beside the record as it stands now: a difference that has been settled is gone without the file being read again.
"""

from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction
from html import escape

import streamlit as st

from core.engine import ZERO
from core.importers import broker
from core.ledger import Desk, EntryError, Row
from core.reports import excel
from ui.components import render_empty_state, render_notice_rail
from ui.ledger_table import ledger_table
from ui import usage
from views.common import apart, attempt, card, count, go, n_of, today, writable
from views.importing import client_of
from views.portfolio import listed

_HEAD = ["Portfolio", "Statement of", "Asset name", "ISIN", "Quantity in Samhita", "Quantity in file", "Difference", "State"]
_BONUS = {Fraction(n) for n in range(2, 21)} | {Fraction(3, 2), Fraction(4, 3), Fraction(5, 4), Fraction(6, 5), Fraction(5, 3), Fraction(5, 2)}


def compare(desk: Desk, pid: int, on: date, rows: list, listing) -> list[list]:
    """[share, ISIN, here, in the file, difference, state] for every share in either."""
    names = desk.know("holding statement", rows, listing)
    assets = {a["name"]: a for a in desk.assets().values()}
    said: dict[str, list] = {}
    for r in rows:
        name, _, isin = names.get(r.asset, (r.asset, "", r.isin))
        line = said.setdefault(name, [isin, ZERO])
        line[1] += r.qty
    here = {desk.assets()[a]["name"]: q for a, (q, _) in desk.book(pid, on).holdings().items()}
    out = []
    for name in sorted({*said, *here}, key=str.casefold):
        a, b = here.get(name, ZERO), said.get(name, ["", ZERO])[1]
        state = "Agrees" if a == b else "Missing in Samhita" if not a else "Missing in file" if not b else "Not matching"
        out.append([name, assets.get(name, {}).get("isin") or said.get(name, [""])[0], a, b, a - b, state])
    return out


def checks(desk: Desk) -> dict[int, dict]:
    """The last statement of each portfolio, set beside the record as it is now: ``day``, ``file``, ``lines``, and ``off``, those that differ."""
    def work() -> dict[int, dict]:
        out = {}
        for pid, c in desk.checked().items():
            lines = compare(desk, pid, c["day"], c["rows"], listed())
            out[pid] = {**c, "lines": lines, "off": [r for r in lines if r[5] != "Agrees"]}
        return out
    return desk._memo(("checks", len(listed())), work)


def whose(desk: Desk, places: list[dict], rows: list[Row], on: date) -> int | None:
    """The portfolio a statement is of, told by what it holds; None when no one plainly fits best."""
    if len(places) == 1:
        return places[0]["id"]
    fits = sorted(((sum(1 for r in got if r[5] == "Agrees"), sum(1 for r in got if r[2] and r[3]), p["id"]) for p in places
                   if (got := compare(desk, p["id"], on, rows, listed()))), reverse=True)
    if not fits or not fits[0][1] or fits[0][1] * 2 < len(rows) and not fits[0][0]:
        return None
    return fits[0][2] if len(fits) < 2 or fits[0][:2] != fits[1][:2] else None


def cause(desk: Desk, pid: int, on: date, line: list, off: list[list]) -> tuple[str, str, dict]:
    """Why a share differs, as far as the record can tell; the words on its button, and what it opens."""
    name, _, here, there, by, _ = line
    aid = next((k for k, a in desk.assets().items() if a["name"] == name), None)
    mine = [t for t in desk.txns(pid) if t.asset == aid and t.date <= on]
    enter = {"kind": "missing", "pid": pid, "asset": name, "qty": -by, "by": on}
    see = {"to": "share", "asset": aid, "pid": pid}
    if short := sum((s.qty for s in desk.book(pid, on).shorts if s.asset == aid), ZERO):
        first = min(s.sold for s in desk.book(pid, on).shorts if s.asset == aid)
        return f"{count(short)} were sold here with no purchase recorded", "Enter purchase", {**enter, "qty": short + max(-by, ZERO), "by": first}
    if near := [t for t in mine if t.kind in ("BUY", "SELL") and t.date > on - timedelta(days=4)]:
        if sum((t.qty if t.kind == "BUY" else -t.qty for t in near), ZERO) == by:
            return f"Traded on {max(t.date for t in near):%d %b}: a broker lists it a day or two later", "See it", see
    if not here or not there:
        other = next((r for r in off if r is not line and r[4] == -by and bool(r[2]) == bool(there)), None)
        twin = next((k for k, a in desk.assets().items() if other and a["name"] == other[0]), None)
        if other and aid and twin:
            return f"{other[0]} differs by as many: perhaps one share under two names", "Join them", {"kind": "join", "drop": aid, "keep": twin}
    if here and there and Fraction(there) / Fraction(here) in _BONUS:
        return "Perhaps a bonus or a split that is not entered", "Look it up", {"to": "actions", "asset": aid}
    if not here:
        if gone := [t.date for t in mine if t.kind == "SELL"]:
            return f"Sold here by {max(gone):%d %b %Y}, and still at the broker", "See it", see
        return "Bought or allotted, and not entered here", "Enter it", enter
    if by < 0:
        return "Bought, or given as a bonus, and not entered here", "Enter it", enter
    return ("Sold, or moved to another account, and not entered here" if by > 0 else ""), "See it", see


# ── the section ──────────────────────────────────────────────────────────────────────────────────────────────────────
_PLACES = [dict(k="name", label="Portfolio"), dict(k="day", label="Statement of"), dict(k="said", label="Result", keep=True)]
_OFF = [dict(k="name", label="Share"), dict(k="why", label="Likely cause", lead=True, wrap=True), dict(k="here", label="Here", num=True), dict(k="there", label="At the broker", num=True),
        dict(k="by", label="Difference", num=True, keep=True), dict(k="do", label="", act=True, keep=True)]


def render(desk: Desk) -> None:
    places = writable(desk)
    if not any(desk.txns(p["id"]) for p in places):
        render_empty_state("Nothing is recorded yet", "Bring in the trades first.", eyebrow="Check with broker")
        return
    _files(desk, places)
    got = {pid: c for pid, c in checks(desk).items() if any(p["id"] == pid for p in places)}
    if not got:
        return
    names = {p["id"]: p["name"] for p in places}
    label = apart(names, names.get, {p["id"]: p["family"] for p in places}.get)
    rows = []
    for p in places:
        c = got.get(p["id"])
        if not c and not desk.txns(p["id"]):
            continue
        said = "Not checked yet" if not c else f"All {len(c['lines'])} agree" if not c["off"] else f"{len(c['off'])} of {len(c['lines'])} differ"
        rows.append({"id": str(p["id"]), "plain": True, "tone": {"said": 2 if c and c["off"] else 0}, "when": f"{c['day']:%d %b %Y}" if c else "",
                     "sort": {"day": c["day"].toordinal() if c else 0}, "cells": {"name": label(p["id"]), "day": f"{c['day']:%d %b %Y}" if c else "", "said": said}})

    def file() -> None:
        lines = [[label(pid), f"{c['day']:%d %b %Y}", *r] for pid, c in got.items() for r in c["lines"]]
        st.download_button("Download", excel("Check with broker", [f"As it stands on {today():%d %b %Y}"], desk.settings(), (_HEAD, lines),
                                             ["@", "@", "@", "@", *["#,##0.######"] * 3, "@"], total=False), f"Check with broker {today():%Y-%m-%d}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="rec_down", on_click=lambda: usage.event("export", "ok", "check with broker as Excel"), help="Every share compared, as an Excel file.")
    with card("rec-places", "Checked", actions=file):
        ledger_table(_PLACES, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="rec_places")
    if off := {pid: c for pid, c in got.items() if c["off"]}:
        _differs(desk, off, label)


def _differs(desk: Desk, off: dict[int, dict], label) -> None:
    groups, do = [], {}
    for pid, c in off.items():
        rows = []
        for r in c["off"]:
            why, press, what = cause(desk, pid, c["day"], r, c["off"])
            key = f"{pid}|{r[0]}"
            do[key] = what
            rows.append({"id": key, "plain": True, "when": why, "sort": {"here": float(r[2]), "there": float(r[3]), "by": float(r[4])},
                         "cells": {"name": r[0], "why": why, "here": count(r[2]), "there": count(r[3]), "by": ("+" if r[4] > 0 else "\u2212") + count(abs(r[4])), "do": press}})
        groups.append({"id": str(pid), "label": label(pid), "rows": rows, "cells": {"name": [label(pid), f"on {c['day']:%d %b %Y}"]}})
    with card("rec-off", "Differences", meta=n_of(len(do), "share")):
        pressed = ledger_table(_OFF, groups, key="rec_off")
    if pressed and pressed[1] in do:
        follow(do[pressed[1]])


def follow(what: dict) -> None:
    """Open what a line's button stands for."""
    if what.get("to") == "share":
        go("holdings", tab_share="Transactions", scope=("portfolio", what["pid"]), holding=what["asset"])
    if what.get("to") == "actions":
        go("update", "Corporate actions", _ca_asset=what["asset"], ca_view="")
    if what.get("to") == "check":
        go("update", "Check with broker")
    if what.get("to") == "trades":
        go("update", "Trades")
    st.session_state["_dialog"] = what
    st.rerun()


def _files(desk: Desk, places: list[dict]) -> None:
    with card("rec-files", "Holding statements") as it, st.container(key="import-body-rec"):
        files = st.file_uploader("Holding statements", type=["csv", "xlsx", "xls", "txt", "html"], accept_multiple_files=True, key=f"rec_file_{st.session_state.get('_rec', 0)}", label_visibility="collapsed")
        if not files:
            it.note = ("The list of holdings from your broker or the depository, a file for each account, with each share's ISIN, symbol or name, and its quantity. "
                       "Each is set beside what the transactions give, and only what differs is shown.")
    if not files:
        return
    names, ready = {p["id"]: p["name"] for p in places}, []
    label = apart(names, names.get, {p["id"]: p["family"] for p in places}.get)
    for n, f in enumerate(files):
        with card(f"import-{n}", f.name if len(f.name) < 60 else f.name[:57] + "…"), st.container(key=f"import-body-{n}"):
            try:
                sheets = broker.open_holdings(f.name, f.getvalue())
                rows = broker.read_holdings(sheets)
                if not rows:
                    raise EntryError("No list of holdings was found in this file. It needs an ISIN, symbol or name, and one column for the quantity held, or one for what is free and one for what is pledged.")
            except EntryError as e:
                st.error(str(e))
                ready.append(None)
                continue
            code = client_of(desk, f.name, next(filter(None, map(broker.client, sheets)), ""), frozenset().union(*map(broker.words, sheets)))
            told = desk.account("", code)
            told = told if told in names else None
            fits = told or whose(desk, places, rows, today())
            a, b = st.columns([2, 1.2])
            pid = a.selectbox("Portfolio", list(names), index=list(names).index(fits) if fits else None, format_func=label, placeholder="Choose", key=f"rec_pid_{n}_{f.file_id}")
            on = b.date_input("Held on the evening of", value=today(), max_value=today(), min_value=date(1950, 1, 1), key=f"rec_on_{n}_{f.file_id}", format="DD/MM/YYYY")
            read = dict.fromkeys(s.head[i].upper() for s in sheets for i in broker.held_by(s.head))
            shares = n_of(len(rows), "share")
            st.caption(f"{shares}, held as in {' + '.join(read).rstrip('.')}." + (f" {code} is {names[told]}'s account." if told and told == pid else " The portfolio is the one whose holdings fit it best." if fits and fits == pid and len(places) > 1 else ""))
            if told and pid and pid != told:
                st.error(f"{code} is {names[told]}'s account, so this statement cannot be set beside another portfolio.")
                pid = None
            ready.append((pid, on, f.name, rows, code or f.name) if pid else None)
    chosen, bad = {r[0] for r in ready if r}, None in ready
    said: list[tuple[str, str, str]] = []
    for pid in chosen:                  # an account with each of two brokers: what both hold is set beside the portfolio
        some = [r for r in ready if r and r[0] == pid]
        if len({r[1] for r in some}) > 1 or len({r[4].casefold() for r in some}) < len(some):
            bad = True
            said.append(("warning", "Two statements", f"Files of {escape(names[pid])} are added together only when they are of one day and of different accounts."))
        elif len(some) > 1:
            said.append(("info", "Added together", f"{escape(names[pid])}: what its {len(some)} statements hold is counted as one."))
        elif len(by := {c["broker"] for c in desk.clients(pid)}) > 1:
            said.append(("info", "More than one broker", f"{escape(names[pid])} has accounts with {' and '.join(escape(b) for b in sorted(filter(None, by)))}. Add the statements of all at once, or what the others hold will show as missing."))
    render_notice_rail([dict(kind=k, title=t, body=b) for k, t, b in said])
    if st.button(f"Check {len(files)} statements" if len(files) > 1 else "Check", type="primary", disabled=bad, key="rec_check"):
        def work() -> bool:
            for pid in chosen:
                some = [r for r in ready if r[0] == pid]
                desk.set_checked(pid, some[0][1], " + ".join(r[2] for r in some), [x for r in some for x in r[3]])
            return True
        if attempt(work, rerun=False):
            st.session_state["_rec"] = st.session_state.get("_rec", 0) + 1
            off = sum(len(c["off"]) for pid, c in checks(desk).items() if pid in chosen)
            st.session_state["_said"] = "Everything agrees" if not off else f"{off} differ{'s' if off == 1 else ''}"
            st.rerun()

