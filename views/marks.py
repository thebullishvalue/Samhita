"""Settings for what is laid over the record: strategies and goals, advisers, benchmarks."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from core import indices
from core.ledger import Desk
from ui.components import render_empty_state, render_table_panel
from views.common import apart, attempt, go, today


# ── strategies and goals ─────────────────────────────────────────────────────────────────────────────────────────────
def strategies(desk: Desk) -> None:
    seen = [f for f in desk.families() if desk.can_family(f["id"], "read")]
    if not seen:
        render_empty_state("Strategies belong to a whole family", "They are for those who may see all of it.", eyebrow="Strategies")
        return
    st.caption("A strategy or goal is a part of your holdings seen by itself: give it purchases and sales, whole or in part, and choose it at the top of the page. "
               "Dividends, bonuses, splits and mergers follow the shares. The portfolios beneath do not change.")
    for f in seen:
        rows, write = desk.strategies(f["id"]), desk.can_family(f["id"], "write")

        def buttons(f=f, rows=rows, write=write) -> None:
            if write and st.button("Add", key=f"st_add_{f['id']}"):
                _strategy_form(desk, f["id"], [])
            if write and rows and st.button("Change one", key=f"st_edit_{f['id']}"):
                _strategy_form(desk, f["id"], rows)
            if write and rows and st.button("Assign many", key=f"st_many_{f['id']}"):
                _assign_form(desk, f["id"], rows)
        table = pd.DataFrame([{"Name": r["name"], "Kind": "Goal" if r["goal"] else "Strategy", "Purchases and sales": f"{r['lines']:,}"} for r in rows],
                             columns=["Name", "Kind", "Purchases and sales"])
        render_table_panel(table, key=f"strategies-{f['id']}", title=f["name"], context="STRATEGIES AND GOALS", meta=str(len(rows)), actions=buttons)
        if rows:
            with st.container(key=f"st-go-{f['id']}", horizontal=True, vertical_alignment="bottom"):
                one = st.selectbox("Look at one", rows, index=None, format_func=lambda r: r["name"], placeholder="Choose one to look at", label_visibility="collapsed", key=f"st_look_{f['id']}")
                if st.button("Open it", disabled=one is None, key=f"st_open_{f['id']}"):
                    go("holdings", scope=("strategy", one["id"]), holding=None)


@st.dialog("Strategy or goal")
def _strategy_form(desk: Desk, family: int, rows: list[dict]) -> None:
    r = st.selectbox("Which", rows, format_func=lambda x: x["name"]) if rows else {}
    k = f"sf_{r.get('id', 'new')}_"
    name = st.text_input("Name", r.get("name", ""), key=k + "name")
    kind = st.segmented_control("Kind", ["Strategy", "Goal"], default="Goal" if r.get("goal") else "Strategy", key=k + "kind") or "Strategy"
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.save_strategy(family, name, kind == "Goal", r.get("id")), "Saved")
    if r and st.button("Delete it", help="The transactions stay where they are."):
        attempt(lambda: desk.delete_strategy(r["id"]), "Deleted")


@st.dialog("Assign many", width="large")
def _assign_form(desk: Desk, family: int, rows: list[dict]) -> None:
    s = st.selectbox("Strategy or goal", rows, format_func=lambda x: x["name"], key="sm_which")
    places = {p["id"]: p["name"] for p in desk.portfolios(family)}
    pid = st.selectbox("Portfolio", list(places), index=0 if len(places) == 1 else None, format_func=places.get, placeholder="Choose", key="sm_pid")
    if pid is None:
        return
    every = desk.assignable(pid)
    names = {r["asset_id"]: r["asset"] for r in every}
    assets = st.multiselect("Shares", sorted(names, key=lambda a: names[a].casefold()), format_func=names.get, placeholder="Every share", key=f"sm_assets_{pid}")
    a, b = st.columns(2)
    first = min((date.fromisoformat(r["date"]) for r in every), default=today())
    since = a.date_input("From", value=first, min_value=date(1950, 1, 1), max_value=today(), key=f"sm_from_{pid}", format="DD/MM/YYYY")
    until = b.date_input("To", value=today(), min_value=date(1950, 1, 1), max_value=today(), key=f"sm_to_{pid}", format="DD/MM/YYYY")
    got, there = desk.assignable(pid, assets, since.isoformat(), until.isoformat()), desk.assigned(s["id"])
    new, old = [r["id"] for r in got if there.get(r["id"]) != ""], [r["id"] for r in got if r["id"] in there]
    st.markdown(f"**{len(got):,}** purchases, sales and transfers; {len(old):,} of them belong to it already.")
    with st.container(horizontal=True):
        if st.button(f"Give it {len(new):,}, whole", type="primary", disabled=not new):
            attempt(lambda: desk.assign(s["id"], new), "Assigned")
        if st.button(f"Take out {len(old):,}", disabled=not old):
            attempt(lambda: desk.unassign(s["id"], old), "Taken out")


# ── advisers ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def advisers(desk: Desk) -> None:
    rows, tags, assets = desk.advisers(), desk.advised(), desk.assets()
    who = {a["id"]: a["name"] for a in rows}
    places = {p["id"]: p for p in desk.portfolios()}
    may = [p for p in places.values() if desk.can(p["id"], "write") and not p["locked"]]

    def buttons() -> None:
        if desk.is_admin and st.button("Add an adviser"):
            _adviser_form(desk, [])
        if desk.is_admin and rows and st.button("Change one"):
            _adviser_form(desk, rows)
        if rows and may and st.button("Set who advised"):
            _tag_form(desk, rows, may)
    if not rows and not desk.is_admin:
        render_empty_state("No adviser is set", "Whoever manages Samhita adds them.", eyebrow="Advisers")
        return
    render_table_panel(pd.DataFrame([{"Name": a["name"], "Email": a["email"] or "—", "Phone": a["phone"] or "—",
                                      "Whole portfolios": str(sum(v == a["id"] and k[1] is None for k, v in tags.items())),
                                      "Single shares": str(sum(v == a["id"] and k[1] is not None for k, v in tags.items()))} for a in rows],
                                    columns=["Name", "Email", "Phone", "Whole portfolios", "Single shares"]),
                       key="advisers", title="Advisers", context="WHO ADVISED", meta=str(len(rows)), actions=buttons)
    if tags:
        render_table_panel(pd.DataFrame([{"Portfolio": places[p]["name"], "Share": assets[a]["name"] if a else "All the rest", "Adviser": who.get(v, "—")}
                                         for (p, a), v in sorted(tags.items(), key=lambda x: (places[x[0][0]]["name"].casefold(), x[0][1] is None, x[0][1] or 0))]),
                           key="advised", title="Set so far", context="PORTFOLIOS AND SHARES", meta=str(len(tags)))
    st.caption("A share's own adviser comes before its portfolio's. Performance, by adviser, then shows what came of the advice.")


@st.dialog("Adviser")
def _adviser_form(desk: Desk, rows: list[dict]) -> None:
    r = st.selectbox("Which", rows, format_func=lambda x: x["name"]) if rows else {}
    k = f"ad_{r.get('id', 'new')}_"
    name = st.text_input("Name", r.get("name", ""), key=k + "name")
    email = st.text_input("Email", r.get("email", ""), key=k + "email", placeholder="Optional")
    phone = st.text_input("Phone", r.get("phone", ""), key=k + "phone", placeholder="Optional")
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.save_adviser(name, email, phone, r.get("id")), "Adviser saved")
    if r and st.button("Delete", help="What they advised on goes to no adviser."):
        attempt(lambda: desk.delete_adviser(r["id"]) or True, "Adviser deleted")


@st.dialog("Who advised")
def _tag_form(desk: Desk, rows: list[dict], may: list[dict]) -> None:
    p = st.selectbox("Portfolio", may, index=0 if len(may) == 1 else None, format_func=apart(may, lambda x: x["name"], lambda x: x["family"]), placeholder="Choose")
    if p is None:
        return
    assets, tags = desk.assets(), desk.advised()
    held = sorted({t.asset for t in desk.txns(p["id"])}, key=lambda a: assets[a]["name"].casefold())
    if st.checkbox("Only shares not set yet", key="tag_only"):
        held = [a for a in held if (p["id"], a) not in tags]
    chosen = st.multiselect("Shares", held, format_func=lambda a: assets[a]["name"], placeholder="The whole portfolio", key=f"tag_{p['id']}")
    who = st.selectbox("Adviser", [None, *rows], format_func=lambda a: a["name"] if a else "No adviser", key="tag_who")
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.tag(p["id"], chosen, who["id"] if who else None) or True, "Set")


# ── benchmarks ───────────────────────────────────────────────────────────────────────────────────────────────────────
def benchmarks(desk: Desk) -> None:
    names, got, blends = desk.measures(), desk.benchmarks(), desk.blends()
    rows, places = [], []

    def add(kind: str, key: int, what: str, name: str, may: bool) -> None:
        mine = got.get((kind, key))
        scope = (kind, key) if kind != "all" else None
        used = names[mine] if mine in names else names[desk.benchmark(scope, family)] if scope else names[indices.FIRST]
        rows.append({"For": name, "Kind": what, "Benchmark": used, "Chosen": "Here" if mine in names else "By the one above it" if scope else "To begin with"})
        if may:
            places.append({"kind": kind, "place": key, "name": f"{name} · {what.lower()}" if scope else name, "family": of, "now": mine or ""})
    family, of = 0, ""
    add("all", 0, "Everything", "Everything", desk.is_admin)
    for f in desk.families():
        family, of = f["id"], f["name"]
        whole = desk.can_family(family, "write")
        add("family", family, "Family", f["name"], whole)
        for g in desk.groups(family):
            add("group", g["id"], "Group", g["name"], whole)
        for p in desk.portfolios(family):
            add("portfolio", p["id"], "Portfolio", p["name"], desk.can(p["id"], "write") and not p["locked"])

    def buttons() -> None:
        if places and st.button("Choose one"):
            _benchmark_form(desk, places, names)
    render_table_panel(pd.DataFrame(rows), key="benchmarks", title="Benchmarks", context="WHAT EACH IS SET BESIDE", meta=str(len(rows)), actions=buttons)

    def blend_buttons() -> None:
        if desk.is_admin and st.button("Add a blend"):
            _blend_form(desk, [])
        if desk.is_admin and blends and st.button("Change a blend"):
            _blend_form(desk, blends)
    render_table_panel(pd.DataFrame([{"Name": b["name"], "Made of": ", ".join(f"{v.normalize():f}% {indices.NAMES.get(k, k)}" for k, v in b["parts"].items())} for b in blends],
                                    columns=["Name", "Made of"]), key="blends", title="Blends", context="SEVERAL INDICES AS ONE", meta=str(len(blends)), actions=blend_buttons)
    st.caption("A portfolio takes its own benchmark, else its group's, else its family's, else the one for everything.")


@st.dialog("Benchmark")
def _benchmark_form(desk: Desk, places: list[dict], names: dict[str, str]) -> None:
    p = st.selectbox("For", places, format_func=apart(places, lambda x: x["name"], lambda x: x["family"]))
    options = ["", *names]
    what = st.selectbox("Benchmark", options, index=options.index(p["now"]) if p["now"] in options else 0,
                        format_func=lambda k: names.get(k, "Nifty 50, to begin with" if p["kind"] == "all" else "The one above it"), key=f"bm_{p['kind']}_{p['place']}")
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.set_benchmark(p["kind"], p["place"], what) or True, "Benchmark set")


@st.dialog("Blend")
def _blend_form(desk: Desk, rows: list[dict]) -> None:
    r = st.selectbox("Which", rows, format_func=lambda x: x["name"]) if rows else {"parts": {}}
    k = f"bl_{r.get('id', 'new')}_"
    name = st.text_input("Name", r.get("name", ""), key=k + "name", placeholder="Such as 70% shares, 30% gold")
    chosen = st.multiselect("Indices", list(indices.NAMES), default=list(r["parts"]), format_func=indices.NAMES.get, max_selections=5, key=k + "of", placeholder="Two to five")
    parts = {c: st.number_input(f"{indices.NAMES[c]}, %", 0.0, 100.0, float(r["parts"].get(c, 0)), 5.0, key=f"{k}{c}") for c in chosen}
    total = sum((Decimal(str(v)) for v in parts.values()), Decimal(0))
    if chosen:
        st.caption(f"In all {total.normalize():f}%. " + ("" if total == 100 else "It must make 100%."))
    if st.button("Save", type="primary", width="stretch", disabled=total != 100 or len(chosen) < 2):
        attempt(lambda: desk.save_blend(name, parts, r.get("id")), "Blend saved")
    if rows and st.button("Delete it", help="Whatever used it goes back to the wider benchmark."):
        attempt(lambda: desk.delete_blend(r["id"]) or True, "Blend deleted")
