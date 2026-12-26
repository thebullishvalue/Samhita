"""Tools: families and portfolios, who may see them, the firm's name on reports, history, and one's own account."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from core.ledger import Desk
from ui.components import panel, render_empty_state, render_table_panel, render_top_bar
from views import gate, marks, reconcile
from views.common import apart, attempt, today, when
from views.portfolio import _md


def render(desk: Desk) -> None:
    render_top_bar(eyebrow="Page", target="TOOLS", status_label=desk.role.upper(), meta_items=[("Signed in as", desk.email)])
    views = ["Portfolios", "Strategies", "Advisers", "Benchmarks", "Reconcile"] + (["Users", "Reports' heading", "History"] if desk.is_admin else []) + ["My account"]
    if st.session_state.get("tool") not in views:
        st.session_state["tool"] = views[0]
    view = st.segmented_control("Tool", views, key="tool", label_visibility="collapsed") or views[0]
    {"Portfolios": _portfolios, "Strategies": marks.strategies, "Advisers": marks.advisers, "Benchmarks": marks.benchmarks,
     "Reconcile": reconcile.render, "Users": _users, "Reports' heading": _firm, "History": _history, "My account": _account}[view](desk)


# ── families and portfolios ──────────────────────────────────────────────────────────────────────────────────────────
def _portfolios(desk: Desk) -> None:
    families = desk.families()
    if desk.is_admin:
        with st.form("add-family", border=True, clear_on_submit=True):
            name = st.text_input("New family", placeholder="Its name")
            if st.form_submit_button("Add family"):
                attempt(lambda: desk.add_family(name), "Family added")
    for f in families:
        rows = desk.portfolios(f["id"])
        write = desk.can_family(f["id"], "write")
        groups = desk.groups(f["id"])

        def buttons(f=f, rows=rows, groups=groups, write=write) -> None:
            if not write:
                return
            if st.button("Add portfolio", key=f"addp_{f['id']}"):
                _portfolio_form(desk, f["id"], None)
            if rows and st.button("Change one", key=f"editp_{f['id']}"):
                _portfolio_form(desk, f["id"], rows)
            if rows and st.button("Groups", key=f"grp_{f['id']}"):
                _group_form(desk, f["id"], rows, groups)
            if desk.is_admin and st.button("Family", key=f"fam_{f['id']}"):
                _family_form(desk, f, bool(rows))

        inside = {g["name"]: set(g["members"]) for g in groups}
        table = pd.DataFrame([{
            "Portfolio": p["name"], "Person": p["entity"] or "—", "Broker": p["broker"] or "—",
            "Groups": ", ".join(n for n, m in inside.items() if p["id"] in m) or "—", "Transactions": f"{len(desk.txns(p['id'])):,}",
            "State": ", ".join(s for s, on in (("locked", p["locked"]), ("set aside", p["aside"]), ("trading", p["trading"])) if on) or "—"} for p in rows])
        render_table_panel(table, key=f"family-{f['id']}", title=f["name"], context="FAMILY", meta=f"{len(rows)} portfolio{'' if len(rows) == 1 else 's'}", actions=buttons)
    if not families:
        render_empty_state("No family yet", "A family holds portfolios, one for each demat account. Importing a file makes both.", eyebrow="Portfolios")


@st.dialog("Portfolio")
def _portfolio_form(desk: Desk, family: int, rows: list[dict] | None) -> None:
    p: dict = {}
    if rows:
        p = st.selectbox("Portfolio", rows, format_func=lambda r: r["name"])
    k = f"pf_{p.get('id', 'new')}_"
    name = st.text_input("Name", p.get("name", ""), key=k + "name")
    full = st.text_input("Full name, for reports", p.get("full_name", ""), key=k + "full")
    people = [e["name"] for e in desk.entities(family)]
    entity = st.selectbox("Person or company", people, index=people.index(p["entity"]) if p.get("entity") else None, accept_new_options=True,
                          placeholder="Optional: gathers one person's accounts", key=k + "entity")
    brokers = desk.brokers()
    broker = st.selectbox("Broker", brokers, index=brokers.index(p["broker"]) if p.get("broker") in brokers else None, accept_new_options=True,
                          placeholder="Optional", key=k + "broker")
    families = {f["id"]: f["name"] for f in desk.families() if desk.can_family(f["id"], "write")}
    to = st.selectbox("Family", list(families), index=list(families).index(family), format_func=families.get, key=k + "family") if len(families) > 1 else family
    trading = st.checkbox("Trading portfolio", bool(p.get("trading")), key=k + "trading", help="Sales are matched to the oldest purchase only, "
                          "without setting same-day trades apart.")
    aside = st.checkbox("Leave out of the family's total", bool(p.get("aside")), key=k + "aside", help="For a list that repeats what other "
                        "portfolios already hold.")
    tds = st.checkbox("Work out tax deducted on dividends", bool(p.get("tds")), key=k + "tds", help="For dividends that Corporate actions adds. The law's own "
                      "rate and yearly limit are used unless others are given.")
    rate = floor = ""
    if tds:
        a, b = st.columns(2)
        rate = a.text_input("Percentage", p.get("tds_rate", ""), key=k + "rate", placeholder="By law: 10")
        floor = b.text_input("When a company pays more than", p.get("tds_floor", ""), key=k + "floor", placeholder="By law: 10,000 a year")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            pid = desk.save_portfolio(to, name, pid=p.get("id"), full_name=full, entity=entity, broker=broker, trading=trading, aside=aside)
            if (tds, rate, floor) != (bool(p.get("tds")), p.get("tds_rate", ""), p.get("tds_floor", "")):
                desk.set_tds(pid, tds, rate if tds else "", floor if tds else "")
            return True
        attempt(work, "Portfolio saved")
    if p:
        if st.button("Unlock" if p["locked"] else "Lock", key=k + "lock", help="A locked portfolio cannot be changed until it is unlocked."):
            attempt(lambda: desk.lock_portfolio(p["id"], not p["locked"]), "Unlocked" if p["locked"] else "Locked")
        if desk.is_admin:
            with st.expander("Delete this portfolio"):
                n = len(desk.txns(p["id"]))
                sure = st.text_input(f"All its {n:,} transactions go with it. Type its name to confirm", key=k + "sure")
                if st.button("Delete", disabled=sure.strip() != p["name"], key=k + "del"):
                    attempt(lambda: desk.delete_portfolio(p["id"]), "Portfolio deleted")


@st.dialog("Groups")
def _group_form(desk: Desk, family: int, rows: list[dict], groups: list[dict]) -> None:
    names = {p["id"]: p["name"] for p in rows}
    g = st.selectbox("Group", [None, *groups], format_func=lambda x: x["name"] if x else "A new group")
    k = f"gr_{g['id'] if g else 'new'}_"
    name = st.text_input("Name", g["name"] if g else "", key=k + "name")
    members = st.multiselect("Portfolios in it", list(names), default=[m for m in (g["members"] if g else []) if m in names], format_func=names.get, key=k + "in")
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.save_group(family, name, members, g["id"] if g else None), "Group saved")
    if g and st.button("Delete the group", help="Its portfolios stay."):
        attempt(lambda: desk.delete_group(family, g["id"]), "Group deleted")


@st.dialog("Family")
def _family_form(desk: Desk, f: dict, full: bool) -> None:
    name = st.text_input("Name", f["name"])
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.rename_family(f["id"], name), "Family saved")
    if st.button("Delete the family", disabled=full, help="Only when it holds no portfolio."):
        attempt(lambda: desk.delete_family(f["id"]), "Family deleted")


# ── users ────────────────────────────────────────────────────────────────────────────────────────────────────────────
_ROLE = {"owner": "Owner", "admin": "Admin", "user": "User"}


def _users(desk: Desk) -> None:
    users = desk.users()
    if code := st.session_state.get("_code"):
        with panel("user-code", "Pass this on", context=code[0]):
            with st.container(key="user-code-body"):
                st.code(code[1], language=None)
                st.caption("It is shown once and works once, for seven days. They choose *First time here* on the sign-in page, and enter their "
                           "email, this code and a password of their own.")
                if st.button("Done"):
                    st.session_state.pop("_code")
                    st.rerun()
    families = {f["id"]: f["name"] for f in desk.families()}
    places = {p["id"]: p["name"] for p in desk.portfolios()}

    def reach(u: dict) -> str:
        if u["role"] != "user":
            return "Everything"
        said = []
        for a in u["access"]:
            what = families.get(a["family_id"]) or places.get(a["portfolio_id"]) or "?"
            said.append(f"{what}: " + ", ".join(n for n, on in (("read", 1), ("write", a["can_write"]), ("import", a["can_import"])) if on))
        return "; ".join(said) or "Nothing yet"

    def buttons() -> None:
        if st.button("Add a user"):
            _user_form(desk, None)
        others = [u for u in users if u["role"] == "user" or (desk.role == "owner" and u["role"] == "admin")]
        if others and st.button("Change one"):
            _user_form(desk, others)

    render_table_panel(pd.DataFrame([{"User": u["email"], "Type": _ROLE[u["role"]], "May see": reach(u),
                                      "State": "Stopped" if not u["active"] else "Active" if u["joined"] else "Has not joined yet"} for u in users]),
                       key="users", title="Access control", context="USERS", meta=f"{sum(u['active'] for u in users)} active", actions=buttons)


@st.dialog("User", width="large")
def _user_form(desk: Desk, others: list[dict] | None) -> None:
    u: dict = {}
    if others:
        u = st.selectbox("User", others, format_func=lambda x: x["email"])
    k = f"us_{u.get('id', 'new')}_"
    if not u:
        email = st.text_input("Email", key=k + "email")
    role = "user"
    if desk.role == "owner":
        role = st.segmented_control("Type", ["user", "admin"], default=u.get("role", "user"), format_func={"user": "Custom access", "admin": "Admin"}.get,
                                    key=k + "role", help="An admin sees and does everything, except to manage other admins.") or "user"
    grid = []
    if role == "user":
        st.caption("Tick what they may do. To share a single portfolio, tick it alone.")
        have = {("f", a["family_id"]) if a["family_id"] else ("p", a["portfolio_id"]): a for a in u.get("access", [])}
        for f in desk.families():
            for key, label in [(("f", f["id"]), f"**{_md(f['name'])}**, all of it"), *((("p", p["id"]), _md(p["name"])) for p in desk.portfolios(f["id"]))]:
                a = have.get(key, {})
                now = [n for n, on in (("Read", bool(a)), ("Write", a.get("can_write")), ("Import", a.get("can_import"))) if on]
                got = st.segmented_control(label, ["Read", "Write", "Import"], selection_mode="multi", default=now, key=f"{k}{key[0]}{key[1]}")
                if got:
                    grid.append({"family_id" if key[0] == "f" else "portfolio_id": key[1], "can_read": 1, "can_write": "Write" in got,
                                 "can_import": "Import" in got})
    if st.button("Save" if u else "Add", type="primary", width="stretch"):
        if u:
            attempt(lambda: desk.set_access(u["id"], role, grid), "Access changed")
        else:
            code = attempt(lambda: desk.add_user(email, role, grid), rerun=False)
            if code:
                st.session_state["_code"] = (email.strip().lower(), code)
                st.rerun()
    if u:
        with st.container(horizontal=True):
            if st.button("Make a new code", help="For someone who has lost their password, or never joined. Their old password stops working."):
                code = attempt(lambda: desk.new_code(u["id"]), rerun=False)
                if code:
                    st.session_state["_code"] = (u["email"], code)
                    st.rerun()
            if st.button("Stop" if u["active"] else "Let back in"):
                attempt(lambda: desk.set_active(u["id"], not u["active"]), "User changed")
        if desk.role == "owner" and u["joined"] and u["active"]:
            with st.expander("Hand over ownership"):
                sure = st.checkbox(f"{u['email']} becomes the owner and I become an admin", key=k + "over")
                if st.button("Hand over", disabled=not sure):
                    attempt(lambda: desk.hand_over(u["id"]), "Ownership handed over")


# ── the rest ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _firm(desk: Desk) -> None:
    now = desk.settings()
    with st.form("firm", border=True):
        firm = st.text_input("Name", now.get("firm", ""), help="Printed at the top of every report.")
        address = st.text_input("Address", now.get("address", ""))
        contact = st.text_input("Email or phone", now.get("contact", ""))
        if st.form_submit_button("Save", type="primary"):
            attempt(lambda: desk.set_settings({"firm": firm.strip(), "address": address.strip(), "contact": contact.strip()}), "Saved")


def _change(r: dict) -> str:
    """What an entry was before, and after when it was changed."""
    def read(s):
        try:
            d = json.loads(s)
        except (TypeError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}
    old, new = read(r["before"]), read(r["after"])
    if old and new:
        return ", ".join(f"{k}: {old.get(k)} → {v}" for k, v in new.items() if old.get(k) != v and k != "access") or "—"
    if old and "qty" in old:
        return f"{old.get('kind', '').title()} on {old.get('date')}, {old.get('qty')} at {old.get('price')}"
    return "—"


def _history(desk: Desk) -> None:
    rows = desk.audit()
    render_table_panel(pd.DataFrame([{"What": r["action"], "On": when(r['at']), "Who": r["email"] or "—", "Portfolio": r["portfolio"] or "—",
                                      "About": r["what"] or "—", "Change": _change(r)} for r in rows]),
                       key="audit", title="Audit trail", context="EVERY CHANGE", meta=f"latest {len(rows)}")
    if desk.role != "owner":
        return
    with panel("versions", "The record itself", context="PRIVATE STORE"):
        with st.container(key="versions-body"):
            st.caption("Every save is kept as a version. Bringing one back is itself a save, so nothing is lost by it. "
                       "Users, their passwords and rights, and the audit trail stay as they are now.")
            st.download_button("Download a copy", desk.copy(), f"samhita {today():%Y-%m-%d}.db", "application/vnd.sqlite3", on_click="ignore")
            if st.button("Show earlier versions"):
                st.session_state["_versions"] = desk.versions()
            if old := st.session_state.get("_versions"):
                pick = st.selectbox("Version", old, index=None, placeholder="Choose", format_func=apart(old, lambda v: f"{when(v['at'])} · {v['what']}"))
                sure = st.checkbox("Bring this version back for everyone")
                if st.button("Bring it back", disabled=not (pick and sure)):
                    st.session_state.pop("_versions")
                    attempt(lambda: desk.restore(pick["ref"]), "Version restored")


def _account(desk: Desk) -> None:
    with st.form("password", border=True):
        old = st.text_input("Present password", type="password", autocomplete="current-password")
        new = st.text_input("New password", type="password", autocomplete="new-password")
        again = st.text_input("The new one again", type="password", autocomplete="new-password")
        if st.form_submit_button("Change password"):
            if new != again:
                st.error("The two new passwords are not the same.")
            else:
                attempt(lambda: (desk.change_password(old, new), gate.stay(desk)), "Password changed")
    with st.container(horizontal=True):
        if st.button("Sign out"):
            gate.sign_out()
        if st.button("Sign out on every device"):
            if attempt(lambda: desk.sign_out_everywhere() or True, rerun=False):
                gate.sign_out()
