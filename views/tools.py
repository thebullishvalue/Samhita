"""Settings: whose, who may see, and how it is kept. Every line opens what it names. And one's own password."""

from __future__ import annotations

import json
from html import escape

import streamlit as st

from core.access import AccessError
from core.ledger import Desk, EntryError
from core.marks import GONE
from core.store import StoreError
from ui.components import panel, render_empty_state
from ui.ledger_table import ledger_table
from views import gate, marks
from views.common import attempt, delete_box, go, tabs, title, today, when
from views.portfolio import _k, _md


def render(desk: Desk) -> None:
    n, m = len(desk.portfolios()), len(desk.families())
    title("Settings", f"{n} portfolio{'' if n == 1 else 's'} in {m} famil{'y' if m == 1 else 'ies'}. You are signed in as {escape(desk.email)}, {_ROLE[desk.role].lower()}.")
    if not desk.is_admin:
        st.session_state["tab_settings"] = "Portfolios"         # the others are not theirs to open, whatever the address asks
    view = tabs("settings") if desk.is_admin else "Portfolios"
    {"Portfolios": _portfolios, "People": _users, "Reports": _firm, "The record": _record}[view](desk)


def _ask(**what) -> None:
    st.session_state["_dialog"] = what


def form(desk: Desk, what: dict) -> None:
    """Open the form of the line that was pressed; its name stands at the top."""
    kind, key = what["kind"][4:], what.get("id")

    def named(rows: list[dict], word: str) -> str:
        return next((r["name"] for r in rows if r["id"] == key), "") if key else f"New {word}"
    names = {"portfolio": lambda: named(desk.portfolios(), "portfolio"), "family": lambda: named(desk.families(), "family"),
             "group": lambda: named([g for f in desk.families() for g in desk.groups(f["id"])], "group"),
             "strategy": lambda: named([s for f in desk.families() for s in desk.strategies(f["id"])], "strategy or goal"),
             "lines": lambda: f"What belongs to {named([s for f in desk.families() for s in desk.strategies(f['id'])], '')}",
             "adviser": lambda: named(desk.advisers(), "adviser"), "advised": lambda: f"What {named(desk.advisers(), '')} advised",
             "blend": lambda: named(desk.blends(), "blend"), "first": lambda: "Benchmark for everything",
             "user": lambda: next((u["email"] for u in desk.users() if u["id"] == key), "") if key else "New person", "version": lambda: "Bring back an earlier version"}
    if not (name := names[kind]()):
        st.session_state["_said"] = GONE
        return st.rerun()
    draw = {"portfolio": _portfolio_form, "family": _family_form, "group": _group_form, "user": _user_form, "strategy": marks.strategy_form, "lines": marks.lines_form,
            "adviser": marks.adviser_form, "advised": marks.advised_form, "blend": marks.blend_form}.get(kind)
    wide = "medium" if kind in ("user", "lines") else "small"

    @st.dialog(_md(name), width=wide)
    def opened() -> None:
        try:
            if not names[kind]():                   # deleted by someone else while the form stood open
                raise EntryError(GONE)
            draw(desk, key) if draw else marks.first_form(desk) if kind == "first" else _version_form(desk, what)
        except (AccessError, EntryError) as e:      # or the right to it was taken away
            st.info(str(e))
            if st.button("Close", type="primary"):
                st.rerun()
    opened()


# ── families, portfolios and groups ──────────────────────────────────────────────────────────────────────────────────
def _portfolios(desk: Desk) -> None:
    families = desk.families()
    over = {f["id"] for f in families if desk.can_family(f["id"], "write")}
    if not families:
        render_empty_state("No portfolio yet" if desk.is_admin else "Nothing is open to you yet", "Import a file under Update, and its portfolio is made with it. Or add one here, and enter its trades by hand."
                           if desk.is_admin else "Whoever added you chooses which portfolios you may see.", eyebrow="Settings")
        if desk.is_admin:
            with st.container(horizontal=True):
                if st.button("Import files", type="primary", key="set_import"):
                    go("update", "Trades")
                st.button("Add a portfolio", key="add_portfolio", on_click=_ask, kwargs={"kind": "set:portfolio"})
        return
    _portfolio_table(desk, families, over)
    seen = [f for f in families if desk.can_family(f["id"], "read")]
    # In pairs, and only those that hold something, or that this user can put something in.
    parts = [draw for draw, shown in (
        (lambda: _family_table(desk, families, over), over or len(families) > 1),
        (lambda: _group_table(desk, seen, over), any(desk.portfolios(f) for f in over) or any(desk.groups(f["id"]) for f in seen)),
        (lambda: marks.strategies(desk, seen), over or any(desk.strategies(f["id"]) for f in seen)),
        (lambda: marks.advisers(desk), desk.is_admin or desk.advisers())) if shown]
    for i in range(0, len(parts), 2):
        for place, draw in zip(st.columns(2), parts[i:i + 2]):
            with place:
                draw()
    marks.benchmarks(desk)


def _portfolio_table(desk: Desk, families: list[dict], over: set[int]) -> None:
    advised, who = desk.advised(), {a["id"]: a["name"] for a in desk.advisers()}
    rows = []
    for f in families:
        some = []
        for p in desk.portfolios(f["id"]):
            mark, source = marks.standing(desk, "portfolio", p["id"], f["id"])
            shares = len({a for (q, a) in advised if q == p["id"] and a})
            state = [s for s, on in (("Locked", p["locked"]), ("Left out of the total", p["aside"]), ("For trading", p["trading"])) if on]
            some.append({"id": str(p["id"]), "plain": not desk.can(p["id"], "write"), "cells": {
                "name": [p["name"], " · ".join(x for x in (p["entity"], p["broker"], *state) if x)], "mark": [mark, source],
                "who": [who.get(advised.get((p["id"], None)), "—"), f"{shares} share{'' if shares == 1 else 's'} by {'itself' if shares == 1 else 'themselves'}" if shares else ""],
                "n": f"{len(desk.txns(p['id'])):,}"}, "sort": {"n": len(desk.txns(p["id"]))}})
        rows.append({"id": f"f{f['id']}", "label": f["name"] if len(families) > 1 else "", "cells": {"name": f["name"]}, "rows": some})
    rows = [g for g in rows if g["rows"]] or rows[:1]
    columns = [dict(k="name", label="Portfolio"), dict(k="mark", label="Benchmark"), *([dict(k="who", label="Adviser")] if who else []), dict(k="n", label="Transactions", num=True, keep=True)]

    def add() -> None:
        st.button("Add a portfolio", key="add_portfolio", on_click=_ask, kwargs={"kind": "set:portfolio"})
    n = len(desk.portfolios())
    with panel("ledger-portfolios", "Portfolios", meta=str(n), actions=add if over else None):
        chosen = ledger_table(columns, rows, key="set_portfolios", menu=[dict(id="see", label="See its holdings")], search="Search portfolios" if n > 12 else "",
                              empty="None yet. Importing a file makes one.")
    if chosen and chosen[0] == "see":
        go("holdings", scope=("portfolio", int(chosen[1])), holding=None)
    if chosen:
        _ask(kind="set:portfolio", id=int(chosen[1]))


def _portfolio_form(desk: Desk, pid: int | None) -> None:
    p: dict = desk.portfolio(pid) if pid else {}
    k = _k(f"pf_{pid or 'new'}") + "_"
    if p.get("locked"):
        st.markdown("It is locked, so nothing in it can be changed, here or by an import.")
        if st.button("Unlock", type="primary", width="stretch"):
            attempt(lambda: desk.lock_portfolio(pid, False) or True, "Unlocked")
        return
    whole = not p or desk.can_family(p["family_id"], "write")       # its name and place are the family's; the rest is its own
    families = {f["id"]: f["name"] for f in desk.families() if desk.can_family(f["id"], "write")}
    family: int | str = p.get("family_id") or next(iter(families), "")
    if whole:
        name = st.text_input("Name", p.get("name", ""), key=k + "name")
        if len(families) > 1 or not p and desk.is_admin:
            family = st.selectbox("Family", list(families), index=list(families).index(family) if family in families else None, format_func=lambda f: families.get(f, f), key=k + "family",
                                  accept_new_options=not p and desk.is_admin, placeholder="Its name")
        old = family if isinstance(family, int) else 0
        full = st.text_input("Full name, for reports", p.get("full_name", ""), key=k + "full", placeholder="As above")
        people = [e["name"] for e in desk.entities(old)] if old else []
        entity = st.selectbox("Person or company", people, index=people.index(p["entity"]) if p.get("entity") in people else None, accept_new_options=True,
                              placeholder="Optional: gathers one person's accounts", key=k + "entity")
        brokers = desk.brokers()
        broker = st.selectbox("Broker", brokers, index=brokers.index(p["broker"]) if p.get("broker") in brokers else None, accept_new_options=True, placeholder="Optional", key=k + "broker")
    if p:
        groups = {g["id"]: g for g in desk.groups(p["family_id"])} if whole and family == p["family_id"] else {}
        inside = [g for g in groups if pid in groups[g]["members"]]
        within = st.multiselect("Groups", list(groups), default=inside, format_func=lambda g: groups[g]["name"], placeholder="In none", key=k + "groups") if groups else inside
        mark = marks.benchmark_box(desk, "portfolio", pid, p["family_id"], k + "mark")
        who, now = {a["id"]: a["name"] for a in desk.advisers()}, desk.advised().get((pid, None))
        adviser = st.selectbox("Adviser", [None, *who], index=[None, *who].index(now) if now in who else 0, format_func=lambda a: who.get(a, "None"), key=k + "who") if who else now
    if whole:
        trading = st.checkbox("Kept for trading", bool(p.get("trading")), key=k + "trading", help="Its shares are stock in trade. A sale is matched to the oldest purchase, without setting same-day trades apart.")
        aside = st.checkbox("Leave out of the family's total", bool(p.get("aside")), key=k + "aside", help="For a list that repeats what other portfolios already hold.")
    tds = st.checkbox("Work out tax deducted on dividends", bool(p.get("tds")), key=k + "tds", help="For dividends that Corporate actions adds. The law's own rate and yearly limit are used unless others are given.")
    rate = floor = ""
    if tds:
        a, b = st.columns(2)
        rate = a.text_input("Percentage", p.get("tds_rate", ""), key=k + "rate", placeholder="By law: 10")
        floor = b.text_input("When a company pays more than", p.get("tds_floor", ""), key=k + "floor", placeholder="By law: 10,000 a year")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            key = pid
            if whole:
                to = family if isinstance(family, int) else desk.add_family(family or "")
                key = desk.save_portfolio(to, name, pid=pid, full_name=full, entity=entity, broker=broker, trading=trading, aside=aside)
            if (tds, rate, floor) != (bool(p.get("tds")), p.get("tds_rate", ""), p.get("tds_floor", "")):
                desk.set_tds(key, tds, rate if tds else "", floor if tds else "")
            if p:
                if set(within) != set(inside) and groups:
                    desk.set_groups(pid, within)
                if mark != desk.benchmarks().get(("portfolio", pid), ""):
                    desk.set_benchmark("portfolio", pid, mark)
                if adviser != now:
                    desk.tag(pid, [], adviser)
            return key
        attempt(lambda: desk.together("portfolio saved", work), "Portfolio saved" if p else "Portfolio added")
    if p:
        if st.button("Lock it", key=k + "lock", help="Nothing in it can then be changed, until it is unlocked here."):
            attempt(lambda: desk.lock_portfolio(pid, True) or True, "Locked")
        if desk.is_admin:
            n = len(desk.txns(pid))
            delete_box("Delete this portfolio", f"Its {n:,} transaction{'' if n == 1 else 's'} go{'es' if n == 1 else ''} with it." if n else "It holds no transaction.",
                       lambda: desk.delete_portfolio(pid), "Portfolio deleted", k, p["name"] if n else "")


def _family_table(desk: Desk, families: list[dict], over: set[int]) -> None:
    def add() -> None:
        st.button("Add a family", key="add_family", on_click=_ask, kwargs={"kind": "set:family"})
    rows = []
    for f in families:
        n = len(desk.portfolios(f["id"]))
        rows.append({"id": str(f["id"]), "cells": {"name": [f["name"], f"{n} portfolio{'' if n == 1 else 's'}"], "mark": list(marks.standing(desk, "family", f["id"], f["id"]))}, "plain": f["id"] not in over})
    with panel("ledger-families", "Families", meta=str(len(rows)), actions=add if desk.is_admin else None):
        chosen = ledger_table([dict(k="name", label="Name"), dict(k="mark", label="Benchmark", num=True, keep=True)], [{"id": "all", "label": "", "cells": {}, "rows": rows}],
                              key="set_families", fold=marks._HALF)
    if chosen:
        _ask(kind="set:family", id=int(chosen[1]))


def _family_form(desk: Desk, fid: int | None) -> None:
    k = _k(f"fm_{fid or 'new'}") + "_"
    now = next((f["name"] for f in desk.families() if f["id"] == fid), "")
    name = st.text_input("Name", now, key=k + "name") if desk.is_admin else now
    mark = marks.benchmark_box(desk, "family", fid, fid, k + "mark") if fid else ""
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if not fid:
                return desk.add_family(name)
            if name != now:
                desk.rename_family(fid, name)
            if mark != desk.benchmarks().get(("family", fid), ""):
                desk.set_benchmark("family", fid, mark)
            return fid
        attempt(lambda: desk.together("family saved", work), "Family saved" if fid else "Family added")
    if fid and desk.is_admin:
        if desk.portfolios(fid):
            st.caption("It can be deleted once it holds no portfolio.")
        else:
            delete_box("Delete this family", "It holds no portfolio.", lambda: desk.delete_family(fid), "Family deleted", k)


def _group_table(desk: Desk, families: list[dict], over: set[int]) -> None:
    names = {p["id"]: p["name"] for p in desk.portfolios()}
    may = any(desk.portfolios(f) for f in over)

    def add() -> None:
        st.button("Add a group", key="add_group", on_click=_ask, kwargs={"kind": "set:group"})
    rows = [{"id": str(g["id"]), "cells": {"name": [g["name"], ", ".join(sorted((names[m] for m in g["members"] if m in names), key=str.casefold)) or "No portfolio in it"],
                                           "mark": list(marks.standing(desk, "group", g["id"], f["id"]))}, "plain": f["id"] not in over} for f in families for g in desk.groups(f["id"])]
    with panel("ledger-groups", "Groups", meta=str(len(rows)) if rows else "", actions=add if may else None):
        chosen = ledger_table([dict(k="name", label="Name"), dict(k="mark", label="Benchmark", num=True, keep=True)], [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="set_groups",
                              fold=marks._HALF, menu=[dict(id="see", label="See its holdings")], empty="Several portfolios of a family, seen as one.")
    if chosen and chosen[0] == "see":
        go("holdings", scope=("group", int(chosen[1])), holding=None)
    if chosen:
        _ask(kind="set:group", id=int(chosen[1]))


def _group_form(desk: Desk, gid: int | None) -> None:
    k = _k(f"gr_{gid or 'new'}") + "_"
    may = {f["id"]: f["name"] for f in desk.families() if desk.can_family(f["id"], "write")}
    g = next((g for f in may for g in desk.groups(f) if g["id"] == gid), {})
    family = g.get("family_id") or (st.selectbox("Family", list(may), format_func=may.get, key=k + "family") if len(may) > 1 else next(iter(may)))
    names = {p["id"]: p["name"] for p in desk.portfolios(family)}
    name = st.text_input("Name", g.get("name", ""), key=k + "name")
    members = st.multiselect("Portfolios in it", list(names), default=[m for m in g.get("members", []) if m in names], format_func=names.get, placeholder="Choose", key=f"{k}in_{family}")
    mark = marks.benchmark_box(desk, "group", gid, family, k + "mark") if gid else ""
    if st.button("Save", type="primary", width="stretch"):
        def work():
            key = desk.save_group(family, name, members, gid)
            if gid and mark != desk.benchmarks().get(("group", gid), ""):
                desk.set_benchmark("group", gid, mark)
            return key
        attempt(lambda: desk.together("group saved", work), "Group saved")
    if gid:
        delete_box("Delete this group", "Its portfolios stay as they are.", lambda: desk.delete_group(family, gid), "Group deleted", k)


# ── people ───────────────────────────────────────────────────────────────────────────────────────────────────────────
_ROLE = {"owner": "Owner", "admin": "Admin", "user": "User"}


def _reach(desk: Desk, grid: list[dict]) -> str:
    families, places = {f["id"]: f["name"] for f in desk.families()}, {p["id"]: p["name"] for p in desk.portfolios()}
    said = []
    for a in grid:
        what = f"{families.get(a['family_id'], 'A family since deleted')}, all of it" if a.get("family_id") else places.get(a.get("portfolio_id"), "A portfolio since deleted")
        said.append(f"{what}: " + ", ".join(n for n, on in (("see", 1), ("change", a.get("can_write")), ("import", a.get("can_import"))) if on))
    return "; ".join(said) or "Nothing yet"


def _users(desk: Desk) -> None:
    users = desk.users()
    if code := st.session_state.get("_code"):
        with panel("user-code", f"Pass this on to {code[0]}"):
            with st.container(key="user-code-body"):
                st.code(code[1], language=None)
                st.caption("It is shown once and works once, for seven days. They choose *First time here* on the sign-in page, and enter their "
                           "email, this code and a password of their own.")
                if st.button("Done"):
                    st.session_state.pop("_code")
                    st.rerun()

    def add() -> None:
        st.button("Add someone", key="add_user", on_click=_ask, kwargs={"kind": "set:user"})

    def reach(u: dict) -> str:
        return "Everything" if u["role"] != "user" else _reach(desk, u["access"])

    def state(u: dict) -> str:
        return "Stopped" if not u["active"] else "" if u["joined"] else "Has not joined yet"
    rows = [{"id": str(u["id"]), "plain": u["id"] == desk.user_id or u["role"] == "owner" or u["role"] == "admin" and desk.role != "owner", "when": reach(u), "cells": {
        "name": [u["email"], " · ".join(x for x in ("You" if u["id"] == desk.user_id else "", state(u)) if x)], "role": _ROLE[u["role"]],
        "sees": reach(u)}, "dim": not u["active"]} for u in users]
    n = sum(u["active"] for u in users)
    with panel("ledger-people", "Who may see and do what", meta=f"{n} {'person' if n == 1 else 'people'}", actions=add):
        chosen = ledger_table([dict(k="name", label="Person"), dict(k="role", label="Type"), dict(k="sees", label="May", wrap=True)], [{"id": "all", "label": "", "cells": {}, "rows": rows}],
                              key="set_people", search="Search people" if len(users) > 12 else "")
    if chosen:
        _ask(kind="set:user", id=int(chosen[1]))


def _user_form(desk: Desk, uid: int | None) -> None:
    u: dict = next((x for x in desk.users() if x["id"] == uid), {})
    k = _k(f"us_{uid or 'new'}") + "_"
    if not u:
        email = st.text_input("Email", key=k + "email")
    role = "user"
    if desk.role == "owner":
        role = st.segmented_control("Type", ["user", "admin"], default=u.get("role", "user"), format_func={"user": "User", "admin": "Admin"}.get,
                                    key=k + "role", help="An admin sees and does everything, except to manage other admins.") or "user"
    grid = []
    if role == "user":
        st.caption("Choose what they may do in each. To share a single portfolio, choose on its line alone.")
        have = {("f", a["family_id"]) if a["family_id"] else ("p", a["portfolio_id"]): a for a in u.get("access", [])}
        for f in desk.families():
            for key, label in [(("f", f["id"]), f"{f['name']}, all of it"), *((("p", p["id"]), p["name"]) for p in desk.portfolios(f["id"]))]:
                a = have.get(key, {})
                now = [n for n, on in (("See", bool(a)), ("Change", a.get("can_write")), ("Import", a.get("can_import"))) if on]
                with st.container(key=f"right-{key[0]}{key[1]}", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
                    st.markdown(f'<div class="right{" all" if key[0] == "f" else ""}">{escape(label)}</div>', unsafe_allow_html=True)
                    got = st.segmented_control(f"{_md(label)}: what they may do", ["See", "Change", "Import"], selection_mode="multi", default=now, key=f"{k}{key[0]}{key[1]}", label_visibility="collapsed")
                if got:
                    grid.append({"family_id" if key[0] == "f" else "portfolio_id": key[1], "can_read": 1, "can_write": "Change" in got, "can_import": "Import" in got})
    if st.button("Save" if u else "Add, and make a code to pass on", type="primary", width="stretch"):
        if u:
            attempt(lambda: desk.set_access(uid, role, grid) or True, "Access changed")
        elif code := attempt(lambda: desk.add_user(email, role, grid), rerun=False):
            st.session_state["_code"] = (email.strip().lower(), code)
            st.rerun()
    if not u:
        return
    with st.container(horizontal=True):
        if st.button("Make a new code", help="For someone who has lost their password, or never joined. Their old password stops working."):
            if code := attempt(lambda: desk.new_code(uid), rerun=False):
                st.session_state["_code"] = (u["email"], code)
                st.rerun()
        if desk.never_here(uid):
            if st.button("Take off the list", help="Their code stops working. They have never been in, so nothing of theirs is lost."):
                attempt(lambda: desk.remove_user(uid) or True, "Taken off the list")
        elif st.button("Stop their access" if u["active"] else "Let them back in"):
            attempt(lambda: desk.set_active(uid, not u["active"]) or True, "Stopped" if u["active"] else "Let back in")
    if desk.role == "owner" and u["joined"] and u["active"]:
        with st.expander("Hand over ownership"):
            sure = st.checkbox(f"{_md(u['email'])} becomes the owner, and I become an admin", key=k + "over")
            if st.button("Hand over", disabled=not sure):
                attempt(lambda: desk.hand_over(uid) or True, "Ownership handed over")


# ── the heading of reports ───────────────────────────────────────────────────────────────────────────────────────────
def _firm(desk: Desk) -> None:
    now = desk.settings()
    with st.form("firm", border=True):
        st.caption("Printed at the head of every report, in PDF and Excel. What is left empty is not printed.")
        firm = st.text_input("Name", now.get("firm", ""))
        address = st.text_input("Address", now.get("address", ""))
        contact = st.text_input("Email or phone", now.get("contact", ""))
        if st.form_submit_button("Save", type="primary"):
            attempt(lambda: desk.set_settings({"firm": firm.strip(), "address": address.strip(), "contact": contact.strip()}) or True, "Saved")


# ── the record ───────────────────────────────────────────────────────────────────────────────────────────────────────
#: The fields of an entry, in words. One without a word here is the app's own, and is not told.
_WORDS = {"date": "date", "qty": "quantity", "price": "price", "amount": "amount", "brokerage": "brokerage", "charges": "charges", "tds": "tax deducted", "note": "note", "ratio": "ratio",
          **{w: w for w in ("name", "full name", "person", "broker", "family", "for trading", "left out of the total", "groups", "address", "email or phone")}}


def _change(desk: Desk, r: dict) -> str:
    """What an entry was before, and after when it was changed."""
    def read(s):
        try:
            d = json.loads(s)
        except (TypeError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}
    old, new = read(r["before"]), read(r["after"])
    if "access" in new:
        was, now = ("everything" if x.get("role") == "admin" else _reach(desk, x.get("access", [])) for x in (old, new))
        return f"{was} → {now}" if was != now else ""
    if old and new:
        return ", ".join(f"{_WORDS[k]}: {old.get(k) or 'none'} → {v or 'none'}" for k, v in new.items() if k in _WORDS and str(old.get(k)) != str(v))
    if old and "qty" in old:
        from core.ledger import KINDS
        return f"{KINDS.get(old.get('kind'), '')} on {old.get('date')}, {old.get('qty')} at {old.get('price')}"
    return ""


def _about(desk: Desk, r: dict) -> str:
    """What it was done to: a transaction by its share."""
    if r["what"]:
        return r["what"]
    try:
        asset = desk.assets().get(json.loads(r["before"])["asset_id"])
    except (TypeError, ValueError, KeyError):
        return ""
    return asset["name"] if asset else ""


def _record(desk: Desk) -> None:
    rows = desk.audit()
    if desk.role == "owner":
        _versions(desk)
    with panel("ledger-history", "Every change", meta=f"The latest {len(rows)}" if len(rows) >= 500 else str(len(rows))):
        ledger_table([dict(k="what", label="What"), dict(k="on", label="When", lead=True), dict(k="who", label="Who"), dict(k="place", label="Portfolio"), dict(k="change", label="From, to", wrap=True)],
                     [{"id": "all", "label": "", "cells": {}, "rows": [
                         {"id": str(r["id"]), "plain": True, "when": when(r["at"]), "find": " ".join(str(x or "") for x in (r["action"], _about(desk, r), r["email"], r["portfolio"], when(r["at"]), _change(desk, r))),
                          "sort": {"on": r["id"]}, "cells": {"what": [r["action"], _about(desk, r)], "on": when(r["at"]), "who": r["email"] or "—", "place": r["portfolio"] or "—", "change": _change(desk, r)}} for r in rows]}],
                     key="set_history", search="Search the changes", empty="Nothing has been changed yet.")


def _versions(desk: Desk) -> None:
    """A copy to keep, and the versions the store keeps."""
    stands = desk.record.version
    kept = st.session_state.get("_versions")
    if not kept or kept[0] != stands:
        try:
            with st.spinner("Reading the versions"):
                kept = (stands, desk.versions(), "")
        except StoreError as e:
            kept = (None, [], str(e))
        st.session_state["_versions"] = kept
    rows = kept[1]

    def copy() -> None:
        st.download_button("Download a copy", desk.copy(), f"Samhita {today():%Y-%m-%d}.db", "application/vnd.sqlite3", key="copy", on_click="ignore", help="The whole record in one file, to keep")
    with panel("ledger-versions", "The record itself", meta=f"The latest {len(rows)} versions" if len(rows) > 1 else "", actions=copy):
        chosen = ledger_table([dict(k="on", label="Saved"), dict(k="what", label="With", keep=True), dict(k="back", label="", act=True, keep=True)], [{"id": "all", "label": "", "cells": {}, "rows": [
            {"id": str(i), "plain": True, "cells": {"on": when(v["at"]), "what": v["what"][:1].upper() + v["what"][1:], "back": "Bring back" if i else ""}} for i, v in enumerate(rows)]}],
            key="set_versions", fixed=True, tall=300, empty=kept[2] or "Earlier versions are not kept where this record is.")
    if chosen and chosen[0] == "back" and int(chosen[1]) < len(rows):
        _ask(kind="set:version", version=rows[int(chosen[1])])


def _version_form(desk: Desk, what: dict) -> None:
    v = what["version"]
    st.markdown(f"The record goes back, for everyone, to how it stood on **{when(v['at'])}**. What was entered since then is no longer in it.")
    st.caption("The present one is kept as a version too, so this can be undone the same way. People, their passwords and rights, and the list of changes stay as they are.")
    if st.button("Bring it back", type="primary", width="stretch"):
        st.session_state.pop("_versions", None)
        attempt(lambda: desk.restore(v["ref"]) or True, "Version brought back")


# ── one's own account ────────────────────────────────────────────────────────────────────────────────────────────────
@st.dialog("Change password")
def password_form(desk: Desk) -> None:
    with st.form("password", border=True):
        old = st.text_input("Present password", type="password", autocomplete="current-password")
        new = st.text_input("New password", type="password", autocomplete="new-password")
        again = st.text_input("The new one again", type="password", autocomplete="new-password")
        if st.form_submit_button("Change password"):
            if new != again:
                st.error("The two new passwords are not the same.")
            else:
                attempt(lambda: (desk.change_password(old, new), gate.stay(desk)), "Password changed")


def sign_out_everywhere(desk: Desk) -> None:
    if attempt(lambda: desk.sign_out_everywhere() or True, rerun=False):
        gate.sign_out()
