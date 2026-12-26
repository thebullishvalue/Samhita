"""Bringing files in: read, show what would happen, then do it. Nothing is saved before it has been shown."""

from __future__ import annotations

from datetime import date

import streamlit as st

from core import importers, listing
from core.importers import mprofit
from core.ledger import KINDS, Aside, Desk, Plan, Row
from ui.components import panel, render_data_table, render_empty_state, render_notice_rail, render_table_panel, render_top_bar
from views.common import REFUSALS, attempt, count, money, scope, scope_family, today, when, writable
from views.portfolio import isin_of, listed, symbol_box


def render(desk: Desk) -> None:
    render_top_bar(eyebrow="Page", target="IMPORT", status_label="SHARES AND ETFS", status_tone="neutral")
    places = writable(desk, "import")
    if not places and not desk.is_admin:
        render_empty_state("Importing is not open to you", "Whoever manages Samhita can allow it, for each family.", eyebrow="Import")
        return
    _files(desk, places)
    _symbols(desk)
    _log(desk)


def _files(desk: Desk, places: list[dict]) -> None:
    files = st.file_uploader(
        "Files", type=["csv", "xlsx"], accept_multiple_files=True, key=f"up_{st.session_state.get('_up', 0)}",
        help="MProfit: open a portfolio, View all transactions, All to date, Export. One file for each portfolio; choose them all "
             "together. Or a list of holdings in Excel, with ASSET NAME, QUANTITY and AVERAGE PRICE.")
    if not files:
        st.caption("MProfit's transaction export (CSV), one for each portfolio, all at once if you like. Or a list of holdings (Excel or CSV) as "
                   "opening balances. A file read twice adds nothing.")
        return
    at = scope(desk)
    families = {f["id"]: f["name"] for f in desk.families()}
    now = families.get(scope_family(desk, at)) if at else None
    options = list(families.values())
    family = st.selectbox("Family", options, index=options.index(now) if now else None, accept_new_options=desk.is_admin,
                          placeholder="Choose, or type a new name" if desk.is_admin else "Choose", key="imp_family")
    fid = next((k for k, v in families.items() if family and v.casefold() == family.strip().casefold()), None)
    ready, blocked = [], False
    for n, f in enumerate(files):
        got = _one_file(desk, places, fid, f, n)
        blocked |= got is None
        ready += [got] if got else []
    named = [r["portfolio"].casefold() for r in ready]
    if len(set(named)) < len(named):
        st.info("Two files go into one portfolio. That is right only if they are parts of one account's record.")
    todo = [r for r in ready if r["new"]]
    if not todo:
        return
    total = sum(r["new"] for r in todo)
    if st.button(f"Import {total:,} transactions", type="primary", disabled=blocked or not family, width="stretch"):
        attempt(lambda: _do(desk, family, fid, todo), rerun=False)
        if st.session_state.get("_imported"):
            st.session_state["_said"] = st.session_state.pop("_imported")
            st.session_state["_up"] = st.session_state.get("_up", 0) + 1
            st.rerun()


def _do(desk: Desk, family: str, fid: int | None, todo: list[dict]) -> None:
    done = 0
    try:
        if fid is None:
            fid = desk.add_family(family)
        for r in todo:
            pid = next((p["id"] for p in desk.portfolios(fid) if p["name"].casefold() == r["portfolio"].casefold()), None)
            if pid is None:
                pid = desk.save_portfolio(fid, r["portfolio"])
            desk.import_rows(pid, r["rows"], r["file"], r["kind"], r["aside"], r["alike"])
            done += 1
    finally:                            # what went in stays in, and is said, whatever stopped the rest
        if done:
            st.session_state["scope"] = ("family", fid)
            st.session_state["_imported"] = f"{done} of {len(todo)} files imported" if done < len(todo) else "Imported"
            match_symbols(desk)


def _one_file(desk: Desk, places: list[dict], fid: int | None, f, n: int) -> dict | None:
    """Draw one file's preview. Returns what to import, {} when there is nothing new, None when it cannot go in yet."""
    data = f.getvalue()
    with panel(f"import-{n}", f.name if len(f.name) < 60 else f.name[:57] + "…"):
        with st.container(key=f"import-body-{n}"):
            on = None
            try:
                try:
                    kind, rows, aside = importers.read(f.name, data)
                except REFUSALS as e:
                    if "no dates" not in str(e):
                        raise
                    on = st.date_input("These were held on", value=None, max_value=today(), min_value=date(1950, 1, 1), key=f"imp_on_{n}",
                                       help="The sheet has no dates. Gains and tax will count from this day.", format="DD/MM/YYYY")
                    if on is None:
                        return None
                    kind, rows, aside = importers.read(f.name, data, on)
                mine = [p["name"] for p in places if p["family_id"] == fid]
                guess = mprofit.portfolio_name(f.name)
                same = next((m for m in mine if m.casefold() == guess.casefold()), None)
                options = mine + ([guess] if guess and not same else [])
                start = same or guess or (mine[0] if len(mine) == 1 else None)
                name = st.selectbox("Portfolio", options, index=options.index(start) if start else None, accept_new_options=True,
                                    placeholder="Choose, or type a new name", key=f"imp_pid_{n}_{fid}",
                                    help="One for each demat account: tax law matches sales to purchases account by account.")
                pid = next((p["id"] for p in places if p["family_id"] == fid and name and p["name"].casefold() == name.strip().casefold()), None)
                plan = desk.plan(pid, rows)
            except REFUSALS as e:
                st.error(str(e))
                return None
            alike = _preview(kind, rows, aside, plan, n)
            if not name:
                return None
            new = len(plan.fresh) + (len(plan.alike) if alike else 0)
            return {"portfolio": name.strip(), "rows": rows, "file": f.name, "kind": kind, "aside": len(aside), "alike": alike, "new": new} if new else {}


def _preview(kind: str, rows: list[Row], aside: list[Aside], plan: Plan, n: int) -> bool:
    days = f"{min(r.date for r in rows):%d %b %Y} to {max(r.date for r in rows):%d %b %Y}" if rows else "no rows"
    st.markdown(f"**{kind}** · {days} · **{len(plan.fresh):,} new**, {plan.already:,} already here"
                + (f", {len(aside):,} left aside" if aside else ""))
    notes = []
    if plan.shorts:
        notes.append({"kind": "warning", "title": "Sales with no purchase", "body": f"{len(plan.shorts)} in this record, most often shares "
                      "allotted in an IPO. They come in, and are listed on the Portfolio page until the purchase is entered."})
    if plan.odd:
        notes.append({"kind": "warning", "title": "Amounts to check", "body": f"{len(plan.odd)} where the amount is more than 5% away from "
                      "quantity × price. They come in as they are; edit them afterwards."})
    others = [a for a in aside if "not held in Samhita yet" in a.why]
    if others:
        notes.append({"kind": "info", "title": "Left aside for now", "body": f"{len(others)} NCD, deposit or other lines. Samhita holds shares and "
                      "ETFs at present. The same file can be read again later."})
    render_notice_rail(notes)
    alike = False
    if plan.alike:
        alike = st.checkbox(f"Also bring in {len(plan.alike)} that look the same as ones typed by hand", key=f"imp_alike_{n}")
    with st.expander("See the lines"):
        import pandas as pd
        tabs = {"New": [r for r, _ in plan.fresh][::-1], "To check": plan.odd, "Sales with no purchase": plan.shorts, "Left aside": aside}
        view = st.segmented_control("Show", [k for k, v in tabs.items() if v] or ["New"], key=f"imp_view_{n}", label_visibility="collapsed")
        chosen = tabs.get(view or next((k for k, v in tabs.items() if v), "New"), [])
        if chosen and isinstance(chosen[0], Row):
            df = pd.DataFrame([{"Asset": r.asset, "Kind": KINDS[r.kind], "Date": f"{r.date:%d %b %Y}", "Quantity": count(r.qty), "Price": money(r.price),
                                "Amount": money(r.amount)} for r in chosen[:300]])
        elif chosen and isinstance(chosen[0], Aside):
            df = pd.DataFrame([{"Line": a.what, "Why": a.why} for a in chosen[:300]])
        else:
            df = pd.DataFrame([{"Asset": a, "Date": f"{d:%d %b %Y}", "Quantity": count(q), "Amount": money(m)} for d, a, q, m in chosen])
        render_data_table(df, max_height=360)
        if len(chosen) > 300:
            st.caption(f"The first 300 of {len(chosen):,}.")
    return alike


# ── symbols ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _held_blank(desk: Desk) -> list[dict]:
    assets = desk.assets()
    mine = {p["id"] for p in writable(desk)} | {p["id"] for p in writable(desk, "import")}
    held = {a for p in mine for a in desk.book(p).lots}
    return [assets[a] for a in sorted(held, key=lambda a: assets[a]["name"]) if not assets[a]["symbol"]]


def match_symbols(desk: Desk) -> int:
    """Give each held share the symbol its name means, where that is certain."""
    blank = _held_blank(desk)
    if not blank:
        return 0
    found = listing.match([a["name"] for a in blank], listed())
    out = {a["id"]: found[a["name"]] for a in blank if a["name"] in found}
    for a in [a for a in blank if a["id"] not in out][:40]:
        if symbol := listing.ask_yahoo(a["name"]):
            out[a["id"]] = (symbol, isin_of(symbol))
    if out:
        desk.set_symbols(out)
    return len(out)


def _symbols(desk: Desk) -> None:
    blank = _held_blank(desk)
    if not blank:
        return
    with panel("import-symbols", "Shares with no symbol", meta=f"{len(blank)} held"):
        with st.container(key="import-symbols-body"):
            st.caption("Their price comes from the market once each has its symbol. Those Samhita was sure of are already set.")
            if st.button("Look them up again"):
                attempt(lambda: match_symbols(desk) and True, "Symbols looked up")
            chosen = {a["id"]: symbol_box(a["name"], "", f"sym_{a['id']}") for a in blank[:12]}
            picked = {k: (v.upper(), isin_of(v.upper())) for k, v in chosen.items() if v}
            if st.button("Save symbols", type="primary", disabled=not picked):
                attempt(lambda: desk.set_symbols(picked), "Symbols saved")
            if len(blank) > 12:
                st.caption(f"{len(blank) - 12} more after these.")


def _log(desk: Desk) -> None:
    rows = desk.imports()
    if not rows:
        return
    import pandas as pd
    render_table_panel(pd.DataFrame([{
        "File": r["file"], "Portfolio": r["portfolio"], "On": when(r['at']), "Read": f"{r['rows']:,}", "Added": f"{r['added']:,}",
        "Left aside": f"{r['aside']:,}", "State": "Undone" if r["undone_at"] else "In"} for r in rows]), key="import-log", title="Imports", context="",
        max_height=300)
    live = [r for r in rows if not r["undone_at"] and desk.can(r["portfolio_id"], "import")]
    if live:
        with st.container(key="import-undo", horizontal=True, vertical_alignment="bottom"):
            pick = st.selectbox("Undo an import", live, index=None, placeholder="Choose the import to undo",
                                format_func=lambda r: f"{r['portfolio']} · {r['added']:,} added · {r['file']}")
            if st.button("Undo it", disabled=pick is None):
                attempt(lambda: desk.undo_import(pick["id"]), "Import undone")
