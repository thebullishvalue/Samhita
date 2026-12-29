"""Corporate actions: found on the exchange's lists for what was held, or entered once for every portfolio that held the share."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape

import streamlit as st

from core import actions
from core.actions import BY_HAND, Action
from core.corporate import Due
from core.engine import INCOME, ZERO
from core.ledger import KINDS, Desk, EntryError, dec, text
from ui.components import render_empty_state, render_notice_rail
from ui.ledger_table import ledger_table
from views.common import REFUSALS, attempt, card, count, go, money, n_of, symbol_changes, symbols_of, today, when, writable
from views.importing import match_symbols
from views.portfolio import _md, _pick

#: MProfit applies corporate actions from this day on.
_START = date(2016, 4, 1)
#: Looked at again behind the last day, for what the exchange listed late.
_BACK = timedelta(days=10)
#: As many days' lists as are fetched without asking: about half a year, some seconds.
AT_ONCE = 130
#: Where what the list gives no figures for is entered: here once for all portfolios, or as a transaction of one.
_ENTER = {"DEMERGER": "DEMERGER", "MERGER": "MERGER", "SCHEME": "DEMERGER", "DIVIDEND?": "DIVIDEND", "SPLIT?": "SPLIT", "DISTRIBUTION?": "DISTRIBUTION",
          "RIGHTS": "add:RIGHTS", "BUYBACK": "add:BUYBACK", "CAPITAL REDUCTION": "add:CAPITAL_RETURN", "DELISTING": "add:WRITE_OFF"}


@dataclass
class Found:
    """What the exchange's lists mean for these portfolios."""
    pids: list[int]
    since: date
    until: date
    actions: list[Action]
    symbols: dict[int, str]
    bad: list[date]
    new: list[Due] = field(default_factory=list)        # to be approved
    hand: list[Due] = field(default_factory=list)       # to be entered by a person, or said not to apply
    left: list[Due] = field(default_factory=list)       # said to be left out
    differs: list[Due] = field(default_factory=list)
    here: int = 0


def mark(d: Due) -> str:
    return json.dumps([d.asset, d.day.isoformat(), d.kind, d.terms])


def span(desk: Desk, pids: list[int]) -> tuple[date, date] | None:
    """The time to look through: since the last time all was dealt with; for a portfolio never looked at, since its first transaction."""
    done, starts = desk.looked(), []
    for p in pids:
        if txns := desk.txns(p):
            starts.append(max(done[p] - _BACK if p in done else txns[0].date, _START))
    return (min(starts), today()) if starts else None


def weigh(desk: Desk, pids: list[int], since: date, until: date, asset: int | None = None) -> Found | None:
    """Set what was found beside the record. None while it has not been looked up."""
    if (got := actions.known(since, until)) is None:
        return None
    return desk._memo(("actions", tuple(pids), since, until, asset), lambda: _weigh(desk, pids, since, until, asset, *got))


def _weigh(desk: Desk, pids: list[int], since: date, until: date, asset: int | None, found: list[Action], bad: list[date]) -> Found:
    held = {t.asset for p in pids for t in desk.txns(p)}
    symbols = {k: s for k, s in symbols_of(desk).items() if k in held and asset in (None, k)}
    name, wanted = actions.now_called(symbol_changes()), set(symbols.values())
    some = [Action(s, x.day, x.kind, x.value, x.said, x.terms) for x in found if (s := name(x.symbol, x.day)) in wanted]
    out = set()
    for pid, m in desk.let_be("action"):
        a, day, kind, terms = json.loads(m)
        out.add((pid, a, date.fromisoformat(day), kind, terms))
    f = Found(pids, since, until, some, symbols, bad)
    for d in desk.due(pids, some, symbols, out):       # a bonus left out makes the later dividends smaller
        if d.state == "here":
            f.here += 1
        elif d.state == "differs":
            f.differs.append(d)
        elif d.state == "hand" and d.kind in KINDS and d.kind not in _ENTER:
            continue                    # a bonus on too few for one whole share gives none: there is nothing to enter
        elif d.key in out:
            f.left.append(d)
        else:
            (f.new if d.state == "new" else f.hand).append(d)
    return f


def waiting(desk: Desk) -> Found | None:
    """What stands to be approved, for the sections' headings and the rail: never waited for, but looked up meanwhile when that takes only moments."""
    pids = [p["id"] for p in writable(desk)]
    if not pids or (days := span(desk, pids)) is None:
        return None
    if (got := weigh(desk, pids, *days)) is None and actions.unread(*days) <= AT_ONCE:
        actions.look_behind(*days)
    return got


# ── the section ──────────────────────────────────────────────────────────────────────────────────────────────────────
def render(desk: Desk) -> None:
    if st.session_state.get("ca_view") == "hand":
        return _by_hand(desk)
    pids = [p["id"] for p in writable(desk)]
    if (days := span(desk, pids)) is None:
        render_empty_state("Nothing is recorded yet", "Bring in the trades first: an action applies to what was held.", eyebrow="Corporate actions")
        return
    assets, held = desk.assets(), {t.asset for p in pids for t in desk.txns(p)}
    if (one := st.session_state.pop("_ca_asset", None)) in held:
        st.session_state["_ca_asked"] = (one, max(_START, min(t.date for p in pids for t in desk.txns(p) if t.asset == one)), today())
    asked = st.session_state.get("_ca_asked")
    if asked and asked[0] not in {None, *held}:
        asked = st.session_state.pop("_ca_asked") and None
    asset, since, until = asked or (None, *days)
    if asked:
        with st.container(key="ca-asked", horizontal=True, vertical_alignment="center", gap="small"):
            one = f'**{_md(assets[asset]["name"])}**, ' if asset else ""
            st.markdown(f"Only {one}{since:%d %b %Y} to {until:%d %b %Y}.")
            if st.button("Show all that waits"):
                st.session_state.pop("_ca_asked")
                st.rerun()
    _said(desk)
    got = _look(desk, pids, since, until, asset)
    if got is None:
        _others(desk, held, days)
        _before(desk)
        return
    if got.bad:
        render_notice_rail([{"kind": "warning", "title": "Not all was looked up", "body": f"The exchange did not answer for {len(got.bad)} day{'' if len(got.bad) == 1 else 's'}"
                             f"{', ' + format(got.bad[0], '%d %b %Y') if len(got.bad) == 1 else ''}, so more may be found once it does. Nothing is lost: those days are asked for again."}])
        if st.button("Try again", key="ca_again"):
            actions.again()
            st.rerun()
    elif not got.new and not got.hand:
        there = f"{got.here:,} that apply are in the record already" if got.here else "None was listed for what was held"
        render_empty_state("Nothing to approve", f"{there}, from {since:%d %b %Y} to {until:%d %b %Y}.", eyebrow="Corporate actions")
        if not asked:
            _done(desk, pids, until)
    if got.new:
        _new(desk, got, asked)
    if got.hand:
        _hand(desk, got.hand)
    if got.differs:
        _told(desk, got.differs, "ca-differs", "Already here, in another amount", "Left as they are", True, meta=n_of(len(got.differs), "action"),
              note="If trades came in after these were added, undo their run below, and they are found again.")
    _notes(desk, got, held, asset)
    if got.left:
        _left(desk, got.left)
    _others(desk, held, days)
    _before(desk)


def _look(desk: Desk, pids: list[int], since: date, until: date, asset: int | None) -> Found | None:
    """Look by itself when that takes moments; ask first when it takes a minute."""
    if (got := weigh(desk, pids, since, until, asset)) is not None:
        return got
    n = actions.unread(since, until)
    if n > AT_ONCE:
        pressed: list[bool] = []
        with card("ca-look", "Dividends, bonuses and splits", context=f"since {since:%d %b %Y}", actions=lambda: pressed.append(st.button("Look up", type="primary", key="ca_find")),
                  note="What the NSE listed for what each portfolio held the day before. Bring in every trade first. It takes up to a minute or two; after this only the days since are read. "
                       "Nothing is saved until you approve it."):
            pass
        if not pressed[0]:
            return None
    words = "Reading the exchange's lists" + (". This takes up to a minute" if n > AT_ONCE else "")
    bar = st.progress(0.0, words)
    found, bad = actions.look(since, until, told=lambda x: bar.progress(min(x, 1.0), words))
    bar.empty()
    if not bad:
        st.rerun()                      # the button has done its work, and the rail and the headings can tell the number
    return _weigh(desk, pids, since, until, asset, found, bad)


def _done(desk: Desk, pids: list[int], until: date) -> None:
    """Nothing waits up to this day: the next look begins here. Written once a week at most, or when a change had set it back."""
    done = desk.looked()
    if old := [p for p in pids if desk.txns(p) and (p not in done or (until - done[p]).days > 6)]:
        try:
            desk.set_looked(old, until)
            actions.look(*span(desk, pids))         # so that the heading does not ask for what has just been done
        except REFUSALS:
            pass                        # it is only looked up again


def _said(desk: Desk) -> None:
    tid, n = st.session_state.get("_ca_last") or (None, 0)
    if tid is None:
        return
    if tid not in {t["id"] for t in desk.tasks()}:
        st.session_state.pop("_ca_last", None)
        return
    render_notice_rail([{"kind": "success", "title": "Added", "body": f"{n:,} record{'' if n == 1 else 's'} came in."}])
    if st.button("Undo", key="ca_undo_last"):
        st.session_state.pop("_ca_last")
        attempt(lambda: desk.undo_task(tid), "Undone")


def _notes(desk: Desk, got: Found, held: set[int], asset: int | None) -> None:
    assets, notes = desk.assets(), []
    if other := sorted(assets[k]["name"] for k, s in got.symbols.items() if s.endswith(".BO")):
        notes.append({"kind": "info", "title": "On the BSE alone", "body": f"{', '.join(escape(n) for n in other[:5])}{f' and {len(other) - 5} more' if len(other) > 5 else ''}: "
                      "the NSE lists no actions for these. Enter them by hand."})
    then = {t.asset for p in got.pids for t in desk.txns(p) if t.date >= got.since} | {a for p in got.pids for a in desk.book(p, got.since).holdings()}
    blank = sorted(assets[k]["name"] for k in held & then if k not in got.symbols and asset in (None, k))       # one sold long before this time is nothing to ask about
    if blank:
        notes.append({"kind": "info", "title": "Not looked up", "body": f"{', '.join(escape(n) for n in blank[:5])}{f' and {len(blank) - 5} more' if len(blank) > 5 else ''} "
                      f"{'has' if len(blank) == 1 else 'have'} no NSE symbol. Give one with Correct, on the share's page."})
    render_notice_rail(notes)
    if blank and not st.session_state.get("_ca_looked"):
        if st.button("Look up their symbols", help="By their names, and by the prices paid on the days they were traded. It can take a minute."):
            attempt(lambda: match_symbols(desk), rerun=False)
            st.session_state["_ca_looked"] = True
            st.rerun()


def _gives(d: Due) -> str:
    if d.kind in INCOME:
        return f"₹{money(d.amount)}"
    if d.kind == "SPLIT":
        return f"{count(d.held)} become {count(d.held * d.ratio)}"
    return f"{count(d.qty)} share{'' if d.qty == 1 else 's'}" + (f" of {d.other}" if d.other else "")


def _terms(d: Due) -> str:
    """As a price is written, ₹6.50 and not ₹6.5. Only here: what is left out is kept under the words as they come."""
    return re.sub(r"(\.\d)(?!\d)", r"\g<1>0", d.terms) if d.terms.startswith("₹") else d.terms or d.note


def _told(desk: Desk, rows: list[Due], key: str, name: str, context: str, there: bool = False, **more) -> None:
    """Actions to read, in the look of every other panel here. ``there``: beside what the record has."""
    assets, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
    columns = [dict(k="name", label="Share"), dict(k="date", label="Date"), dict(k="what", label="Action"), dict(k="held", label="Held", num=True),
               dict(k="gives", label="Gives", num=True, keep=True), *([dict(k="there", label="In the record", num=True, keep=True)] if there else [])]
    with card(key, name, context=context, **more):
        ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": [
            {"id": str(i), "plain": True, "sort": {"date": d.day.toordinal(), "held": float(d.held), "gives": float(d.amount or d.qty)}, "cells": {
                "name": [assets[d.asset]["name"], places[d.portfolio]], "date": f"{d.day:%d %b %Y}", "what": [KINDS.get(d.kind, d.kind), _terms(d)],
                "held": count(d.held), "gives": _gives(d), "there": f"₹{money(d.there)}" if d.amount else count(d.there)}} for i, d in enumerate(rows)]}], key=key.replace("-", "_"), tall=460)


# ── to be approved ───────────────────────────────────────────────────────────────────────────────────────────────────
_NEW = [dict(k="name", label="Share"), dict(k="date", label="Date"), dict(k="what", label="Action"), dict(k="held", label="Held", num=True),
        dict(k="gives", label="Gives", num=True, keep=True), dict(k="do", label="", act=True, keep=True)]


def _rows(desk: Desk, rows: list[Due], press) -> list[dict]:
    assets, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
    out = []
    for d in rows:
        name, what = assets[d.asset]["name"], BY_HAND.get(d.kind) or KINDS.get(d.kind, d.kind)
        out.append({"id": f"{d.portfolio}|{mark(d)}", "when": f"{d.day:%d %b %Y} · {what}", "find": f"{name} {places[d.portfolio]} {what}",
                    "sort": {"date": d.day.toordinal(), "held": float(d.held), "gives": float(d.amount or d.qty)}, "can": [press[1]],
                    "cells": {"name": [name, places[d.portfolio]], "date": f"{d.day:%d %b %Y}", "what": [what, _terms(d)], "held": count(d.held),
                              "gives": [_gives(d), f"TDS ₹{money(d.tds)}"] if d.tds else _gives(d) if d.state == "new" else "", "do": press[0]}})
    return out


def _press(desk: Desk, pressed: tuple[str, str] | None, rows: list[Due]) -> tuple[str, Due] | None:
    if not pressed:
        return None
    d = next((d for d in rows if f"{d.portfolio}|{mark(d)}" == pressed[1]), None)
    if d and pressed[0] == "open":
        go("holdings", holding=d.asset, tab_share="Transactions")
    return (pressed[0], d) if d else None


def _new(desk: Desk, got: Found, asked) -> None:
    kinds = Counter(KINDS.get(d.kind, d.kind).lower() for d in got.new)
    income, taken = sum((d.amount for d in got.new), ZERO), sum((d.tds for d in got.new), ZERO)
    add: list[bool] = []
    with card("ca-new", "To approve", actions=lambda: add.append(st.button(f"Add {f'all {len(got.new):,}' if len(got.new) > 1 else 'it'}", type="primary", key="ca_add")), context=" · ".join(f"{n} {k if n == 1 else 'bonuses' if k == 'bonus' else k + 's'}" for k, n in kinds.items()),
               meta=f"{got.here:,} already here" if got.here else "",
              note=f"Income of ₹{money(income)}" + (f", with ₹{money(taken)} of tax deducted." if taken else ". Tax deducted is worked out in portfolios that ask for it, in Settings.") if income else ""):
        pressed = ledger_table(_NEW, [{"id": "all", "label": "", "cells": {}, "rows": _rows(desk, got.new, ("Leave out", ""))}], key="ca_new",
                               search="Search these" if len(got.new) > 12 else "", tall=460)
    if add[0]:
        what = f"{got.since:%d %b %Y} to {got.until:%d %b %Y}" + (f", {desk.assets()[asked[0]]['name']}" if asked and asked[0] else "")
        if tid := attempt(lambda: desk.apply_actions(got.new, got.actions, got.symbols, what), rerun=False):
            st.session_state["_ca_last"] = (tid, len(got.new))
            st.rerun()
    if (hit := _press(desk, pressed, got.new)) and hit[0] == "do":
        attempt(lambda: desk.set_let_be("action", [(hit[1].portfolio, mark(hit[1]))]) or True, "Left out. It stands under Left out, further down")


_HAND = [_NEW[0], _NEW[1], dict(k="what", label="In the exchange's words"), _NEW[3], _NEW[5]]
_HAND_MENU = [dict(id="do", label="Enter it"), dict(id="skip", label="It does not apply")]


def _hand(desk: Desk, rows: list[Due]) -> None:
    one, none = len(rows) == 1, []
    with card("ca-hand", "Needs your entry", actions=lambda: none.append(st.button("It does not apply" if one else f"None of these {len(rows)} apply", key="ca_none")), context="The list gives no figures", meta=n_of(len(rows), "action"),
              note="Rights and buybacks count only if you took part. For a demerger or merger the company publishes the ratio and the split of cost."):
        pressed = ledger_table(_HAND, [{"id": "all", "label": "", "cells": {}, "rows": _rows(desk, rows, ("Enter it", ""))}], key="ca_hand", menu=_HAND_MENU,
                               search="Search these" if len(rows) > 12 else "", tall=400)
    if none[0]:
        attempt(lambda: desk.set_let_be("action", [(d.portfolio, mark(d)) for d in rows]) or True, "Noted. They stand under Left out")
    if not (hit := _press(desk, pressed, rows)):
        return
    act, d = hit
    if act == "skip":
        attempt(lambda: desk.set_let_be("action", [(d.portfolio, mark(d))]) or True, "Noted. It stands under Left out")
    if act == "do":
        kind = _ENTER[d.kind]
        if kind.startswith("add:"):
            st.session_state["_dialog"] = {"kind": kind, "asset": d.asset, "at": ("portfolio", d.portfolio), "day": d.day}
        else:
            hand(desk, kind, d.asset, d.day)
        st.rerun()


def _left(desk: Desk, rows: list[Due]) -> None:
    with card("ca-left", "Left out", meta=n_of(len(rows), "action")):
        pressed = ledger_table(_HAND, [{"id": "all", "label": "", "cells": {}, "rows": _rows(desk, rows, ("Bring back", ""))}], key="ca_left", tall=300)
    if (hit := _press(desk, pressed, rows)) and hit[0] == "do":
        attempt(lambda: desk.set_let_be("action", [(hit[1].portfolio, mark(hit[1]))], False) or True, "It stands to be approved again")


def _others(desk: Desk, held: set[int], days: tuple[date, date]) -> None:
    """The less usual ways in: one by hand, or a time already looked through."""
    with st.container(key="ca-others", horizontal=True, gap="small"):
        if st.button("Enter one by hand"):
            hand(desk)
            st.rerun()
        with st.popover("Look up other dates"):
            assets = desk.assets()
            with st.form("ca-again", border=False):
                asset = st.selectbox("Share", [None, *sorted(held, key=lambda k: assets[k]["name"].casefold())], format_func=lambda k: assets[k]["name"] if k else "Every share")
                a, b = st.columns(2)
                since = a.date_input("From", value=days[0], min_value=actions.FIRST, max_value=today(), format="DD/MM/YYYY")
                until = b.date_input("To", value=today(), min_value=actions.FIRST, max_value=today(), format="DD/MM/YYYY")
                if st.form_submit_button("Look up", type="primary", width="stretch"):
                    if since > until:
                        st.error("The first day is after the last.")
                    else:
                        st.session_state["_ca_asked"] = (asset, since, until)
                        st.rerun()


# ── by hand ──────────────────────────────────────────────────────────────────────────────────────────────────────────
_KINDS = ["DIVIDEND", "BONUS", "SPLIT", "DEMERGER", "MERGER", "DISTRIBUTION"]


def hand(desk: Desk, kind: str = "DIVIDEND", asset: int | None = None, day: date | None = None) -> None:
    """Open the form, with what is known already filled in and nothing left of the last one."""
    s = st.session_state
    for k in ("cah_each", "cah_new", "cah_old", "cah_other", "cah_kept", "ca_out"):
        s.pop(k, None)
    s["ca_view"], s["cah_kind"], s["cah_day"], s["cah_asset"] = "hand", kind, day, desk.assets()[asset]["name"] if asset else None


def _by_hand(desk: Desk) -> None:
    with st.container(key="ledger-back"):
        back = st.button("Back to what waits", icon=":material/arrow_back:", type="tertiary")
    if back:
        st.session_state.pop("ca_view")
        st.rerun()
    with card("ca-hand-form", "Enter one by hand") as it, st.container(key="import-body-hand"):
        a, b, c = st.columns([1.2, 2.4, 1.2])
        kind = a.selectbox("Action", _KINDS, format_func=KINDS.get, key="cah_kind")
        with b:
            name = _pick(desk, "Share", "cah_asset")
        day = c.date_input("Ex-date", value=None, max_value=today(), min_value=date(1950, 1, 1), key="cah_day", format="DD/MM/YYYY")
        x, y, z = st.columns([1.2, 1.2, 2.4])
        other = kept = ""
        if kind in ("DIVIDEND", "DISTRIBUTION"):
            first, second = x.text_input("Rupees a share", key="cah_each"), "1"
        elif kind == "SPLIT":
            first, second = x.text_input("Face value from", key="cah_new"), y.text_input("to", key="cah_old")
        else:
            first, second = x.text_input("New shares", key="cah_new"), y.text_input("for every", key="cah_old")
            if kind != "BONUS":
                with z:
                    other = _pick(desk, "New share", "cah_other") or ""
                if kind == "DEMERGER":
                    kept = x.text_input("Cost that stays with the old share, %", key="cah_kept", help="The company publishes it, for instance 95.32.")
        needed = {"the share": name, "the ex-date": day, "rupees a share" if kind in ("DIVIDEND", "DISTRIBUTION") else "the terms": first.strip() and second.strip(),
                  "the new share": other or kind not in ("DEMERGER", "MERGER"), "the cost that stays": kept.strip() or kind != "DEMERGER"}
        if left := [what for what, there in needed.items() if not there]:
            it.note = escape(f"Still needed: {', '.join(left)}. It is then worked out for every portfolio that held the share the day before.")
            return
        ids = {a["name"].casefold(): k for k, a in desk.assets().items()}
        aid = ids.get(" ".join(name.split()).casefold())
        try:
            n, per = dec(first), dec(second)
            part = dec(kept) / 100 if kept else None
            if n <= 0 or per <= 0 or part is not None and not 0 < part <= 1:
                raise EntryError("Enter figures above zero" + (", and a percentage up to 100." if kept else "."))
            if kind == "SPLIT" and n == per:
                raise EntryError("The two face values are the same.")
        except EntryError as e:
            st.error(str(e))
            return
        terms = "" if kind in ("DIVIDEND", "DISTRIBUTION") else f"{text(n)} to {text(per)}" if kind == "SPLIT" else f"{text(n)}:{text(per)}"
        made = [Action("by hand", day, kind, n / per, "", terms, other, part)]
        symbols = {aid: "by hand"} if aid else {}
        pids = [p["id"] for p in writable(desk)]
        due = desk.due(pids, made, symbols)
        if here := [d for d in due if d.state in ("here", "differs")]:
            places = {p["id"]: p["name"] for p in desk.portfolios()}
            it.note = escape(f"Already in the record for {', '.join(places[d.portfolio] for d in here)}.")
        if due and not any(d.state in ("new", "here", "differs") for d in due):
            it.note = "Too few were held for a whole new share. The company pays such parts in cash."
    if not due:
        render_empty_state("No one held it", f"No portfolio you may change held {_md(name)} on {day - timedelta(days=1):%d %b %Y}.", eyebrow="By hand")
        return
    new = [d for d in due if d.state == "new"]
    if new:
        _offer(desk, pids, new, made, symbols, f"{KINDS[kind]}, {name}, {day:%d %b %Y}")


def _offer(desk: Desk, pids: list[int], new: list[Due], found: list[Action], symbols: dict[int, str], what: str) -> None:
    """What was entered by hand, for each portfolio that held the share, less those left out."""
    places = {p["id"]: p["name"] for p in desk.portfolios()}
    out = []
    if len(new) > 1:
        kept = st.pills("For", [d.portfolio for d in new], default=[d.portfolio for d in new], format_func=places.get, selection_mode="multi", key="ca_for")
        out = [d.key for d in new if d.portfolio not in kept]
    chosen = [d for d in new if d.key not in out]
    if not chosen:
        return
    _told(desk, chosen, "ca-by-hand", "To be added", KINDS.get(chosen[0].kind, ""), meta=n_of(len(chosen), "portfolio"))
    if st.button(f"Add {f'all {len(chosen)}' if len(chosen) > 1 else 'it'}", type="primary", key="cah_add"):
        if tid := attempt(lambda: desk.apply_actions(chosen, found, symbols, what), rerun=False):
            st.session_state["_ca_last"] = (tid, len(chosen))
            st.session_state.pop("ca_view")
            st.rerun()


# ── added before ─────────────────────────────────────────────────────────────────────────────────────────────────────
_TASKS = [dict(k="name", label="For"), dict(k="n", label="Records", num=True, keep=True), dict(k="do", label="", act=True, keep=True)]


def _before(desk: Desk) -> None:
    """Each time some were added, to be taken out together."""
    if not (tasks := desk.tasks()):
        return
    rows = [{"id": str(r["id"]), "plain": True, "sort": {"n": r["added"]}, "cells": {
        "name": [r["what"], f"{when(r['at'])} · {r['email'] or 'someone since removed'}"], "n": f"{r['added']:,}", "do": "Undo"}} for r in tasks]
    with card("ca-tasks", "Added earlier", meta=n_of(len(rows), "time")):
        pressed = ledger_table(_TASKS, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="ca_tasks", tall=260)
    if pressed and pressed[0] == "do":
        st.session_state["_dialog"] = {"kind": "undo", "what": "task", "id": int(pressed[1])}
