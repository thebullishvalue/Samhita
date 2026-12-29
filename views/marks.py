"""Settings for what is laid over the record: strategies and goals, advisers, benchmarks. A table for each, whose rows open."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import streamlit as st

from core import indices
from core.ledger import Desk, EntryError
from ui.ledger_table import ledger_table
from views.common import apart, attempt, card, delete_box, family_box, settled, today
from views.portfolio import _k

_HALF = 400                 # two tables stand side by side; one folds as on a phone only when it is narrower than this


def _ask(**what) -> None:
    st.session_state["_dialog"] = what


def _s(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


# ── strategies and goals ─────────────────────────────────────────────────────────────────────────────────────────────
def strategies(desk: Desk, families: list[dict]) -> None:
    """For those who may see a whole family."""
    may = {f["id"] for f in families if desk.can_family(f["id"], "write")}
    rows = [{**s, "family": f["name"]} for f in families for s in desk.strategies(f["id"])]

    def add() -> None:
        st.button("Add a strategy or goal", key="add_strategy", on_click=_ask, kwargs={"kind": "set:strategy"})
    with card("ledger-strategies", "Strategies and goals", actions=add if may else None):
        chosen = ledger_table([dict(k="name", label="Name"), dict(k="lines", label="Trades in it", num=True, keep=True)], [{"id": "all", "label": "", "cells": {}, "rows": [
            {"id": str(s["id"]), "cells": {"name": [s["name"], " · ".join(["Goal" if s["goal"] else "Strategy", *([s["family"]] if len(families) > 1 else [])])], "lines": f"{s['lines']:,}"},
             "sort": {"lines": s["lines"]}, "plain": s["family_id"] not in may, "can": ["write"] if s["family_id"] in may else []} for s in rows]}],
            key="set_strategies", fold=_HALF, menu=[dict(id="lines", label="Choose what belongs to it", when="write"), dict(id="see", label="See its holdings")],
            empty="A part of the holdings, seen by itself: a goal, or a way of investing. You choose the purchases that belong to it.")
    if chosen:
        act, sid = chosen[0], int(chosen[1])
        if act == "see":
            from views.common import go
            go("holdings", scope=("strategy", sid), holding=None)
        _ask(kind="set:lines" if act == "lines" else "set:strategy", id=sid)


def strategy_form(desk: Desk, sid: int | None) -> None:
    r = desk.strategy(sid) if sid else {}
    k = _k(f"sf_{sid or 'new'}") + "_"
    may = {f["id"]: f["name"] for f in desk.families() if desk.can_family(f["id"], "write")}
    family = r.get("family_id") or family_box(desk, may, k + "family")
    name = st.text_input("Name", r.get("name", ""), key=k + "name", placeholder="Such as Retirement")
    kind = settled(k + "kind", ("Strategy", "Goal"), "Goal" if r.get("goal") else "Strategy")
    st.segmented_control("Kind", ("Strategy", "Goal"), key=k + "kind")
    if not r:
        st.caption("Then choose the purchases and sales that belong to it. Dividends, bonuses and splits follow the shares. The portfolios do not change.")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if family is None:
                raise EntryError("Choose a family.")
            key = desk.save_strategy(family, name, kind == "Goal", sid)
            if not sid:                             # nothing belongs to it yet: that comes next
                _ask(kind="set:lines", id=key)
            return key
        attempt(work, f"{kind} saved")
    if r:
        delete_box(f"Delete this {'goal' if r['goal'] else 'strategy'}", "Its purchases and sales stay in their portfolios. Which of them belonged to it is forgotten.",
                   lambda: desk.delete_strategy(sid), "Deleted", k)


def lines_form(desk: Desk, sid: int) -> None:
    s = desk.strategy(sid)
    st.caption("Its purchases, sales and transfers. Dividends, bonuses and splits follow the shares.")
    places = {p["id"]: p["name"] for p in desk.portfolios(s["family_id"])}
    if not places:
        st.info("This family has no portfolio yet.")
        return
    pid = st.selectbox("Portfolio", list(places), index=0 if len(places) == 1 else None, format_func=places.get, placeholder="Choose", key=_k("sm_pid"))
    if pid is None:
        return
    every = desk.assignable(pid)
    if not every:
        st.info("This portfolio has no purchase or sale yet.")
        return
    names = {r["asset_id"]: r["asset"] for r in every}
    order = sorted(names, key=lambda a: names[a].casefold())
    assets = st.multiselect("Shares", order, format_func=apart(order, names.get), placeholder="Every share", key=_k(f"sm_assets_{pid}"))
    a, b = st.columns(2)
    first = min(date.fromisoformat(r["date"]) for r in every)
    since = a.date_input("From", value=first, min_value=date(1950, 1, 1), max_value=today(), key=_k(f"sm_from_{pid}"), format="DD/MM/YYYY")
    until = b.date_input("To", value=today(), min_value=date(1950, 1, 1), max_value=today(), key=_k(f"sm_to_{pid}"), format="DD/MM/YYYY")
    got, there = desk.assignable(pid, assets, since.isoformat(), until.isoformat()), desk.assigned(sid)
    new, old = [r["id"] for r in got if there.get(r["id"]) != ""], [r["id"] for r in got if r["id"] in there]
    st.markdown(f"**{_s(len(got), 'trade')}** in these days, of which {len(old):,} {'belongs' if len(old) == 1 else 'belong'} to it.")
    with st.container(horizontal=True):
        if st.button(f"Add {len(new):,}" if new else "All are in it", type="primary", disabled=not new):
            attempt(lambda: desk.assign(sid, new), f"{_s(len(new), 'trade')} added")
        if old and st.button(f"Take out {len(old):,}"):
            attempt(lambda: desk.unassign(sid, old), f"{_s(len(old), 'trade')} removed")


# ── advisers ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def advisers(desk: Desk) -> None:
    rows, tags, assets = desk.advisers(), desk.advised(), desk.assets()
    places = {p["id"]: p for p in desk.portfolios()}
    may = any(desk.can(p["id"], "write") and not p["locked"] for p in places.values())

    def said(aid: int) -> tuple[str, list[dict]]:
        mine = sorted(((places[p]["name"], a) for (p, a), v in tags.items() if v == aid), key=lambda x: (x[0].casefold(), x[1] is not None, assets[x[1]]["name"].casefold() if x[1] else ""))
        whole, some = sum(a is None for _, a in mine), sum(a is not None for _, a in mine)
        return " and ".join(x for x in (whole and _s(whole, "portfolio"), some and _s(some, "share")) if x) or "Nothing yet", [
            {"id": f"{aid}:{i}", "cells": {"name": f"{assets[a]['name']}, in {place}" if a else f"{place}, the whole of it", "on": ""}} for i, (place, a) in enumerate(mine)]

    def add() -> None:
        st.button("Add an adviser", key="add_adviser", on_click=_ask, kwargs={"kind": "set:adviser"})
    told = {a["id"]: said(a["id"]) for a in rows}
    with card("ledger-advisers", "Advisers", actions=add if desk.is_admin else None):
        chosen = ledger_table([dict(k="name", label="Name"), dict(k="on", label="Advised on", num=True, keep=True)], [{"id": "all", "label": "", "cells": {}, "rows": [
            {"id": str(a["id"]), "cells": {"name": [a["name"], " · ".join(x for x in (a["email"], a["phone"]) if x)], "on": told[a["id"]][0]}, "kids": told[a["id"]][1],
             "plain": not desk.is_admin} for a in rows]}],
            key="set_advisers", fold=_HALF, menu=[dict(id="advised", label="Say what they advised")] if may else [],
            empty="Who advised on what. Performance can then show what came of each one's advice.")
    if chosen:
        _ask(kind="set:advised" if chosen[0] == "advised" else "set:adviser", id=int(chosen[1].partition(":")[0]))


def adviser_form(desk: Desk, aid: int | None) -> None:
    r = next((a for a in desk.advisers() if a["id"] == aid), {})
    k = _k(f"ad_{aid or 'new'}") + "_"
    name = st.text_input("Name", r.get("name", ""), key=k + "name")
    email = st.text_input("Email", r.get("email", ""), key=k + "email", placeholder="Optional")
    phone = st.text_input("Phone", r.get("phone", ""), key=k + "phone", placeholder="Optional")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            key = desk.save_adviser(name, email, phone, aid)
            if not aid and any(desk.can(p["id"], "write") and not p["locked"] for p in desk.portfolios()):
                _ask(kind="set:advised", id=key)
            return key
        attempt(work, "Adviser saved")
    if r:
        delete_box("Delete this adviser", "What they advised on then stands under no adviser.", lambda: desk.delete_adviser(aid), "Adviser deleted", k)


def advised_form(desk: Desk, aid: int) -> None:
    """All that one adviser advised in a portfolio, shown as it stands and changed there."""
    st.caption("A share's own adviser comes before the whole portfolio's.")
    may = [p for p in desk.portfolios() if desk.can(p["id"], "write") and not p["locked"]]
    p = st.selectbox("Portfolio", may, index=0 if len(may) == 1 else None, format_func=apart(may, lambda x: x["name"], lambda x: x["family"]), placeholder="Choose", key=_k(f"av_{aid}"))
    if p is None:
        return
    assets, tags, names = desk.assets(), desk.advised(), {a["id"]: a["name"] for a in desk.advisers()}
    k = _k(f"av_{aid}_{p['id']}") + "_"
    before = tags.get((p["id"], None))
    whole = st.checkbox("The whole portfolio", before == aid, key=k + "whole")
    if whole and before not in (None, aid):
        st.caption(f"In place of {names.get(before, 'another')}.")
    had = sorted({t.asset for t in desk.txns(p["id"])}, key=lambda a: assets[a]["name"].casefold())
    other = {a: v for (q, a), v in tags.items() if q == p["id"] and a and v != aid}
    label = apart(had, lambda a: assets[a]["name"] + (f" ({names.get(other[a], 'another')})" if a in other else ""))
    chosen = st.multiselect("These shares", had, default=[a for a in had if tags.get((p["id"], a)) == aid], format_func=label, placeholder="None by itself", key=k + "some")
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.advise(aid, p["id"], whole, chosen) or True, "Saved")


# ── benchmarks ───────────────────────────────────────────────────────────────────────────────────────────────────────
def standing(desk: Desk, kind: str, place: int, family: int) -> tuple[str, str]:
    """The benchmark of a portfolio, a group or a family, and where it comes from."""
    got, names = desk.benchmarks(), desk.measures()
    if got.get((kind, place)) in names:
        return names[got[kind, place]], "its own"
    return wider(desk, kind, place, family)


def wider(desk: Desk, kind: str, place: int, family: int) -> tuple[str, str]:
    """What it is set beside when it has no benchmark of its own."""
    got, names, way = desk.benchmarks(), desk.measures(), []
    if kind == "portfolio":
        way = [(("group", g["id"]), f"from {g['name']}") for g in desk.groups(family) if place in g["members"]]
    if kind != "family":
        way.append((("family", family), "from the family"))
    return next(((names[got[k]], said) for k, said in (*way, (("all", 0), "")) if got.get(k) in names), (names[indices.FIRST], ""))


def benchmark_box(desk: Desk, kind: str, place: int, family: int, key: str) -> str:
    """Choose one; the empty choice says what it comes to."""
    now, names = desk.benchmarks().get((kind, place), ""), desk.measures()
    options = ["", *names]
    if kind == "all":
        rest = f"{names[indices.FIRST]}, to begin with"
    else:       # never the bare name of an index: the box knows a choice by its words, and would take the one for the other
        what, said = wider(desk, kind, place, family)
        rest = f"{what}, {said or 'as for everything'}"
    return st.selectbox("Benchmark", options, index=options.index(now) if now in options else 0, format_func=lambda x: names.get(x, rest), key=key,
                        help="What its returns are set beside.")


def benchmarks(desk: Desk) -> None:
    blends, got, names = desk.blends(), desk.benchmarks(), desk.measures()
    if not blends and not desk.is_admin:
        return
    first = names.get(got.get(("all", 0), ""), names[indices.FIRST])

    def add() -> None:
        st.button("Add a blend", key="add_blend", on_click=_ask, kwargs={"kind": "set:blend"})
    rows = [{"id": "all", "cells": {"name": ["For everything", "Unless another is chosen"], "of": first}, "plain": not desk.is_admin},
            *({"id": str(b["id"]), "cells": {"name": [b["name"], "A blend"], "of": ", ".join(f"{v.normalize():f}% {indices.NAMES.get(c, c)}" for c, v in b["parts"].items())}, "plain": not desk.is_admin}
              for b in blends)]
    with card("ledger-benchmarks", "Benchmarks", meta=f"{len(names) - len(blends)} indices" + (f" and {_s(len(blends), 'blend')}" if blends else ""), actions=add if desk.is_admin else None):
        chosen = ledger_table([dict(k="name", label="Name"), dict(k="of", label="Made of", num=True, wrap=True, keep=True)], [{"id": "all", "label": "", "cells": {}, "rows": rows}],
                              key="set_benchmarks", fixed=True)
    if chosen:
        _ask(kind="set:first") if chosen[1] == "all" else _ask(kind="set:blend", id=int(chosen[1]))


def first_form(desk: Desk) -> None:
    what = benchmark_box(desk, "all", 0, 0, _k("bm_all"))
    if st.button("Save", type="primary", width="stretch"):
        attempt(lambda: desk.set_benchmark("all", 0, what) or True, "Benchmark set")


def blend_form(desk: Desk, bid: int | None) -> None:
    r = next((b for b in desk.blends() if b["id"] == bid), {"parts": {}})
    k = _k(f"bl_{bid or 'new'}") + "_"
    name = st.text_input("Name", r.get("name", ""), key=k + "name", placeholder="Such as 70% shares, 30% gold")
    chosen = st.multiselect("Indices", list(indices.NAMES), default=list(r["parts"]), format_func=indices.NAMES.get, max_selections=5, key=k + "of", placeholder="Two to five")
    parts = {c: st.number_input(f"{indices.NAMES[c]}, %", 0.0, 100.0, float(r["parts"].get(c, 0)), 5.0, key=f"{k}{c}") for c in chosen}
    total = sum((Decimal(str(v)) for v in parts.values()), Decimal(0))
    if chosen:
        st.caption(f"Total {total.normalize():f}%." + ("" if total == 100 else " It must make 100%.") )
    if st.button("Save", type="primary", width="stretch"):
        if total != 100 or len(chosen) < 2:
            return st.error("Choose at least two indices." if len(chosen) < 2 else "The parts must make 100%.")
        attempt(lambda: desk.save_blend(name, parts, bid), "Blend saved")
    if bid:
        used = sum(v == f"blend:{bid}" for v in desk.benchmarks().values())
        delete_box("Delete this blend", f"It is the benchmark in {_s(used, 'place')}, which then go{'es' if used == 1 else ''} back to the wider one." if used else "Nothing uses it.",
                   lambda: desk.delete_blend(bid), "Blend deleted", k)
