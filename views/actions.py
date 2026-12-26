"""Corporate actions: found on the exchange's lists for what was held, or entered once for every portfolio that held the share."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st

from core import actions
from core.actions import BY_HAND, Action
from core.corporate import Due
from core.engine import ZERO
from core.ledger import KINDS, Desk, EntryError, Scope, dec, text
from ui.components import render_empty_state, render_notice_rail, render_table_panel, render_top_bar
from views.common import NONE, apart, attempt, count, go, money, scope_name, symbol_changes, symbols_of, today, when, writable
from views.importing import match_symbols
from views.portfolio import _md, _pick

#: MProfit applies corporate actions from this day on.
_START = date(2016, 4, 1)
_VIEWS = ["From the exchange", "By hand", "Added before"]


def render(desk: Desk, at: Scope) -> None:
    render_top_bar(eyebrow="Portfolio", target=scope_name(desk, at).upper(), status_label="CORPORATE ACTIONS")
    if not writable(desk):
        render_empty_state("Nothing to change here", "You may read these portfolios. Whoever keeps them adds their corporate actions.", eyebrow="Corporate actions")
        return
    st.session_state.setdefault("ca_view", _VIEWS[0])
    view = st.segmented_control("View", _VIEWS, key="ca_view", label_visibility="collapsed") or _VIEWS[0]
    if done := st.session_state.pop("_ca_done", None):
        st.session_state["_ca_last"] = done
    if last := st.session_state.get("_ca_last"):
        _said(desk, *last)
    {"From the exchange": _found, "By hand": _by_hand, "Added before": _before}[view](desk, at)


def _said(desk: Desk, tid: int, n: int) -> None:
    if tid not in {t["id"] for t in desk.tasks()}:
        st.session_state.pop("_ca_last", None)
        return
    render_notice_rail([{"kind": "success", "title": "Added", "body": f"{n:,} record{'' if n == 1 else 's'} came in, as one task."}])
    with st.container(key="ledger-toolbar", horizontal=True, gap="small"):
        if st.button("Undo task"):
            st.session_state.pop("_ca_last")
            attempt(lambda: desk.undo_task(tid), "Undone")
        if st.button("Continue", type="primary"):
            st.session_state.pop("_ca_last")
            go("portfolio", holding=None)


# ── from the exchange ────────────────────────────────────────────────────────────────────────────────────────────────
def _found(desk: Desk, at: Scope) -> None:
    mine = {p["id"] for p in writable(desk)}
    pids = [p for p in desk.members(at) if p in mine]
    if at[0] == "strategy":
        render_empty_state("They follow by themselves", "Add bonuses, splits and dividends to the portfolio itself, chosen in the rail. A strategy takes its part of them.",
                           eyebrow="Corporate actions")
        return
    if not pids:
        render_empty_state("Locked, or not yours to change", "Choose another portfolio in the rail.", eyebrow="Corporate actions")
        return
    assets = desk.assets()
    held = {t.asset for p in pids for t in desk.txns(p)}
    first = min((t.date for p in pids for t in desk.txns(p)), default=None)
    if first is None:
        render_empty_state("Nothing is recorded here yet", "Import or enter the transactions first: an action applies to what was held.", eyebrow="Corporate actions")
        return
    a, b, c = st.columns([2.4, 1.2, 1.2])
    options = [None, *sorted(held, key=lambda k: assets[k]["name"].casefold())]
    one = st.session_state.pop("_ca_asset", None)
    if one in held:
        st.session_state["ca_asset"] = one
    if st.session_state.get("ca_asset") not in options:
        st.session_state.pop("ca_asset", None)
    asset = a.selectbox("Share", options, format_func=lambda k: assets[k]["name"] if k else "Every share", key="ca_asset")
    since = b.date_input("From", value=max(first, _START), min_value=actions.FIRST, max_value=today(), key=f"ca_from_{at}", format="DD/MM/YYYY")
    until = c.date_input("To", value=today(), min_value=actions.FIRST, max_value=today(), key=f"ca_to_{at}", format="DD/MM/YYYY")
    st.caption("Dividends, bonuses, splits and trusts' distributions, as the NSE listed them, for whoever held the share the day before. Bring in "
               "every transaction first. What is already in the record is left alone.")
    asked = (tuple(pids), asset, since, until)
    if st.button("Find", type="primary") or st.session_state.pop("_ca_again", False):
        if since > until:
            st.error("The first day is after the last.")
            return
        bar = st.progress(0.0, "Reading the exchange's lists. The first time takes up to a minute")
        found, bad = actions.between(since, until, told=lambda x: bar.progress(min(x, 1.0), "Reading the exchange's lists. The first time takes up to a minute"))
        bar.empty()
        name = actions.now_called(symbol_changes())
        symbols = symbols_of(desk)
        wanted = {s for k, s in symbols.items() if k in held}
        found = [Action(s, x.day, x.kind, x.value, x.said, x.terms) for x in found if (s := name(x.symbol, x.day)) in wanted]
        st.session_state["_ca_found"] = (asked, found, bad)
    got = st.session_state.get("_ca_found")
    if not got or got[0] != asked:
        return
    _, found, bad = got
    symbols = {k: s for k, s in symbols_of(desk).items() if asset in (None, k)}
    due = desk.due(pids, found, symbols)
    notes = []
    if bad:
        notes.append({"kind": "warning", "title": "Some days could not be read", "body": f"The exchange did not answer for {len(bad)} day{'' if len(bad) == 1 else 's'}"
                      f"{', ' + format(bad[0], '%d %b %Y') if len(bad) == 1 else ''}. Press Find again: only those are asked for."})
    blank = sorted(assets[k]["name"] for k in held if k not in symbols and asset in (None, k))
    if other := sorted(assets[k]["name"] for k, s in symbols.items() if k in held and s.endswith(".BO")):
        notes.append({"kind": "info", "title": "On the BSE alone", "body": f"{', '.join(escape(n) for n in other[:5])}{f' and {len(other) - 5} more' if len(other) > 5 else ''}: "
                      "the NSE lists no actions for these. Enter them by hand."})
    if blank:
        notes.append({"kind": "info", "title": "Not looked up", "body": f"{', '.join(escape(n) for n in blank[:5])}{f' and {len(blank) - 5} more' if len(blank) > 5 else ''} "
                      f"{'has' if len(blank) == 1 else 'have'} no NSE symbol. Give one from the share's menu, under Name and symbol."})
    render_notice_rail(notes)
    if blank and not st.session_state.get("_ca_looked"):
        if st.button("Look up their symbols", help="By their names, and by the prices paid on the days they were traded. It can take a minute."):
            attempt(lambda: match_symbols(desk), rerun=False)
            st.session_state["_ca_looked"] = st.session_state["_ca_again"] = True
            st.rerun()
    here = sum(d.state == "here" for d in due)
    _offer(desk, pids, [d for d in due if d.state == "new"], found, symbols, f"{since:%d %b %Y} to {until:%d %b %Y}" + (f", {assets[asset]['name']}" if asset else ""),
           f"{here:,} already here" if here else "")
    if odd := [d for d in due if d.state == "differs"]:
        render_table_panel(_frame(desk, odd, True), key="ca-differs", title="Already here, in another amount", context="LEFT AS THEY ARE", meta=str(len(odd)))
        st.caption("If trades came in after these were added, undo their run under Added before, and find them again.")
    _hand(desk, [d for d in due if d.state == "hand"])


def _gives(d: Due) -> str:
    if d.kind in ("DIVIDEND", "DISTRIBUTION"):
        return f"₹{money(d.amount)}"
    if d.kind == "SPLIT":
        return f"{count(d.held)} become {count(d.held * d.ratio)}"
    return f"{count(d.qty)} share{'' if d.qty == 1 else 's'}" + (f" of {d.other}" if d.other else "")


def _frame(desk: Desk, rows: list[Due], there: bool = False) -> pd.DataFrame:
    assets, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
    return pd.DataFrame([{"Share": assets[d.asset]["name"], "Date": f"{d.day:%d %b %Y}", "Action": KINDS.get(d.kind, d.kind), "Terms": d.terms or d.note,
                          "Held": count(d.held), "Gives": _gives(d), **({"In the record": money(d.there) if d.amount else count(d.there)} if there else
                                                                       {"TDS": money(d.tds) if d.tds else NONE} if any(x.tds for x in rows) else {}),
                          "Portfolio": places[d.portfolio]} for d in rows])


def _offer(desk: Desk, pids: list[int], new: list[Due], found: list[Action], symbols: dict[int, str], what: str, meta: str) -> None:
    """The records to add, less those left out, added as one task."""
    if not new:
        render_empty_state("Nothing new", "Every action that applies is already in the record." if meta else "No action was found for what was held.", eyebrow="Corporate actions")
        return
    assets, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
    names = {d.key: f"{assets[d.asset]['name']} · {KINDS.get(d.kind, d.kind)} · {d.day:%d %b %Y} · {places[d.portfolio]}" for d in new}
    out = st.multiselect("Leave out", list(names), format_func=names.get, placeholder="Nothing: all of them are added", key="ca_out")
    if out:                             # a bonus left out makes the later dividends smaller
        new = [d for d in desk.due(pids, found, symbols, out) if d.state == "new"]
    chosen = [d for d in new if d.key not in out]

    def button() -> None:
        if st.button(f"Add {len(chosen):,} record{'' if len(chosen) == 1 else 's'}", type="primary", disabled=not chosen):
            tid = attempt(lambda: desk.apply_actions(chosen, found, symbols, what), rerun=False)
            if tid:
                st.session_state["_ca_done"] = (tid, len(chosen))
                st.rerun()
    kinds = Counter(KINDS.get(d.kind, d.kind).lower() for d in chosen)
    render_table_panel(_frame(desk, chosen), key="ca-new", title="To be added", context=" · ".join(f"{n} {k if n == 1 else 'bonuses' if k == 'bonus' else k + 's'}" for k, n in kinds.items()).upper(),
                       meta=meta, actions=button, max_height=520)
    income = sum((d.amount for d in chosen), ZERO)
    taken = sum((d.tds for d in chosen), ZERO)
    if income:
        st.caption(f"Income of ₹{money(income)}" + (f", with ₹{money(taken)} of tax deducted." if taken else ". Tax deducted is worked out in portfolios that ask "
                   "for it, under Tools, Portfolios, Change one."))


def _hand(desk: Desk, rows: list[Due]) -> None:
    if not rows:
        return
    assets, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
    render_table_panel(pd.DataFrame([{"Share": assets[d.asset]["name"], "Date": f"{d.day:%d %b %Y}", "What": BY_HAND.get(d.kind, d.kind), "In the exchange's words": d.note,
                                      "Held": count(d.held), "Portfolio": places[d.portfolio]} for d in rows]),
                       key="ca-hand", title="To be entered by hand", context="THE LIST GIVES NO FIGURES", meta=str(len(rows)), max_height=420)
    st.caption("Rights and buybacks count only if you took part. For a demerger or merger the company publishes the ratio and the split of cost: enter "
               "it under By hand, once for all portfolios.")


# ── by hand ──────────────────────────────────────────────────────────────────────────────────────────────────────────
_KINDS = ["DIVIDEND", "BONUS", "SPLIT", "DEMERGER", "MERGER", "DISTRIBUTION"]


def _by_hand(desk: Desk, at: Scope) -> None:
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
        st.caption(f"Still needed: {', '.join(left)}. It is then worked out for every portfolio that held the share the day before.")
        return
    ids = {a["name"].casefold(): k for k, a in desk.assets().items()}
    aid = ids.get(" ".join(name.split()).casefold())
    try:
        n, per = dec(first), dec(second)
        part = dec(kept) / 100 if kept else None
        if n <= 0 or per <= 0 or part is not None and not 0 < part <= 1:
            raise EntryError("Enter figures above zero, and a percentage up to 100.")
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
    if not due:
        render_empty_state("No one held it", f"No portfolio you may change held {_md(name)} on {day - timedelta(days=1):%d %b %Y}.", eyebrow="By hand")
        return
    if here := [d for d in due if d.state in ("here", "differs")]:
        places = {p["id"]: p["name"] for p in desk.portfolios()}
        st.caption(f"Already in the record for {', '.join(places[d.portfolio] for d in here)}.")
    new = [d for d in due if d.state == "new"]
    if new or here:
        _offer(desk, pids, new, made, symbols, f"{KINDS[kind]}, {name}, {day:%d %b %Y}", "already here" if here else "")
    else:
        st.info("Too few were held for a whole new share. The company pays such parts in cash.")


# ── added before ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _before(desk: Desk, at: Scope) -> None:
    rows = desk.tasks()
    if not rows:
        render_empty_state("Nothing yet", "Each time corporate actions are added, they stand here as one task, to be undone together.", eyebrow="Added before")
        return
    render_table_panel(pd.DataFrame([{"What": r["what"], "Added": when(r["at"]), "By": r["email"] or NONE, "Records": f"{r['added']:,}"} for r in rows]),
                       key="ca-tasks", title="Added before", context="LATEST FIRST", meta=str(len(rows)))
    names = {r["id"]: f"{r['what']} · {when(r['at'])}" for r in rows}
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    pick = a.selectbox("Undo", list(names), format_func=apart(names, names.get), index=None, placeholder="Choose what to take out", key="ca_undo")
    if b.button("Undo task", disabled=pick is None, width="stretch"):
        attempt(lambda: desk.undo_task(pick), "Undone")
