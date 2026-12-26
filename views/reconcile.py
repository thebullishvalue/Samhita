"""Reconcile: what the broker says is held, beside what the record works out."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core.engine import ZERO
from core.importers import broker
from core.ledger import Desk, EntryError
from core.reports import excel
from ui.components import render_empty_state, render_notice_rail, render_table_panel
from views.common import apart, count, go, today
from views.portfolio import listed

_HEAD = ["Asset name", "ISIN", "Quantity in Samhita", "Quantity in file", "Difference", "State"]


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


def render(desk: Desk) -> None:
    portfolios = desk.portfolios()
    if not portfolios:
        render_empty_state("No portfolio yet", "Import one first.", eyebrow="Reconcile")
        return
    a, b, c = st.columns([2, 1.4, 1.2])
    f = a.file_uploader("Holding statement", type=["csv", "xlsx"], key="rec_file",
                        help="From the broker or the depository: a sheet with each share's ISIN, symbol or name, and its quantity.")
    names = {p["id"]: p["name"] for p in portfolios}
    pid = b.selectbox("Portfolio", list(names), format_func=apart(names, names.get, {p["id"]: p["family"] for p in portfolios}.get), index=0 if len(names) == 1 else None, placeholder="Choose", key="rec_pid")
    on = c.date_input("Statement of", value=today(), max_value=today(), min_value=date(1950, 1, 1), key="rec_on", format="DD/MM/YYYY")
    if not f or pid is None:
        st.caption("Upload what the broker says is held. Samhita sets it beside what the transactions give, share by share.")
        return
    try:
        rows = broker.read_holdings(broker.open_sheet(f.name, f.getvalue()))
        if not rows:
            raise EntryError("No list of holdings was found in this file. It needs a quantity, and an ISIN, symbol or name.")
    except EntryError as e:
        st.error(str(e))
        return
    got = compare(desk, pid, on, rows, listed())
    off = [r for r in got if r[5] != "Agrees"]
    render_notice_rail([{"kind": "warning", "title": "Unreconciled", "body": f"{len(off)} of {len(got)} shares differ. A missing import, bonus, split or "
                         "IPO allotment is the usual reason."}] if off else
                       [{"kind": "success", "title": "Reconciled", "body": f"All {len(got)} shares agree with the statement."}])
    states = {"Unreconciled": off, **{s: [r for r in got if r[5] == s] for s in ("Not matching", "Missing in Samhita", "Missing in file")},
              "Reconciled": [r for r in got if r[5] == "Agrees"]}
    options = [k for k, v in states.items() if v]
    view = st.segmented_control("Show", options, default=options[0], key=f"rec_view_{len(off)}", label_visibility="collapsed",
                                format_func=lambda k: f"{k} {len(states[k])}") or options[0]

    ids = {a["name"]: k for k, a in desk.assets().items()}

    def buttons() -> None:
        st.download_button("Excel", excel("Reconciliation", [f"Portfolio: {names[pid]}", f"As on {on:%d %b %Y}", f"Statement: {f.name}"], desk.settings(),
                                          (_HEAD, got), ["@", "@", *["#,##0.######"] * 3, "@"], total=False), f"Reconciliation {names[pid]}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")

    render_table_panel(pd.DataFrame([[r[0], r[1] or "—", count(r[2]), count(r[3]), ("+" if r[4] > 0 else "") + count(r[4]) if r[4] >= 0 else
                                      "\u2212" + count(-r[4]), r[5]] for r in states[view]], columns=_HEAD), key="reconcile", title=names[pid],
                       context=f"{on:%d %b %Y}".upper(), meta=f"{len(states[view])} shares", actions=buttons, max_height=560, sign_color_cols={"Difference"})
    here = [r[0] for r in states[view] if r[0] in ids]
    if here:
        with st.container(key="reconcile-go", horizontal=True, vertical_alignment="bottom"):
            name = st.selectbox("Look at one", here, index=None, placeholder="Choose a share", key="rec_go")
            if st.button("See its transactions", disabled=name is None):
                go("holdings", tab_share="Transactions", scope=("portfolio", pid), holding=ids[name])
