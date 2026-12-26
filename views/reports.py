"""Reports: made on screen, then saved as Excel or PDF from the same rows."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.ledger import Desk, Scope
from core.reports import excel, indian, pdf
from ui.components import render_empty_state, render_table_panel, render_top_bar
from views.common import count, percent, scope_family, scope_name, signed
from views.portfolio import Quotes, summary_rows

_HEAD = ["Asset name", "Quantity", "Avg. pur. price", "Amt. invested", "Curr. price", "Today's gain", "Today's gain %", "Overall gain",
         "Overall gain %", "Current value"]


def render(desk: Desk, at: Scope, quotes: Quotes, as_of: str) -> None:
    held = desk.holdings(at, quotes)
    render_top_bar(eyebrow="Portfolio", target=scope_name(desk, at).upper(), status_label="PORTFOLIO SUMMARY", meta_items=[("As of", as_of)])
    if not held:
        render_empty_state("Nothing is held here", "The report needs at least one holding.", eyebrow="Portfolio summary")
        return
    rows = summary_rows(held)
    show = [[r[0], count(r[1]) if r[1] is not None else "", *(indian(v) if v is not None else "" for v in r[2:5]),
             signed(r[5]) if r[5] is not None else "—", percent(r[6]), signed(r[7]), percent(r[8]), indian(r[9])] for r in rows]
    names = {f["id"]: f["name"] for f in desk.families()}
    about = [f"Family: {names[scope_family(desk, at)]}", f"Portfolio: {scope_name(desk, at)}", f"As on {as_of}", "Stocks & ETFs"]
    firm = desk.settings()
    file = "Portfolio Summary " + "".join(c if c.isalnum() or c in " -" else " " for c in scope_name(desk, at)).strip()

    def buttons() -> None:
        fmt = ["@", "#,##0.######", *["#,##0.00"] * 8]
        st.download_button("Excel", excel("Portfolio summary", about, firm, (_HEAD, rows), fmt), f"{file}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")
        st.download_button("PDF", pdf("Portfolio summary", about, firm, (_HEAD, rows), [0, 0, *[2] * 8]), f"{file}.pdf", "application/pdf",
                           on_click="ignore")

    render_table_panel(pd.DataFrame(show, columns=_HEAD), key="report-summary", title="Portfolio summary", context="STOCKS & ETFS",
                       meta=f"{len(held)} holdings", actions=buttons, max_height=720, sign_color_cols={"Today's gain", "Today's gain %", "Overall gain",
                                                                                                     "Overall gain %"})
