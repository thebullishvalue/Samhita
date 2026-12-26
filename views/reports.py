"""Reports: chosen, made on screen, then saved as Excel, PDF or CSV from the same rows."""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal

import pandas as pd
import streamlit as st

from core.ledger import Desk, Scope, text
from core.reports import excel, indian, pdf
from core.statements import KINDS_OF, Report, build
from ui.components import render_empty_state, render_notice_rail, render_table_panel, render_top_bar
from views.common import NONE, count, period, quotes_on, scope_family, scope_name, signed, today
from views.portfolio import Quotes

_SOON = 300                             # lines a PDF is made of at once; a longer one is made when asked for
_FEW = 2000                             # lines drawn on screen; a saved file has them all


def _show(r: Report) -> pd.DataFrame:
    def cell(v, i):
        if v is None:
            return "" if r.total else NONE
        if isinstance(v, str):
            return v
        if isinstance(v, date):
            return f"{v:%d %b %Y}"
        if r.head[i] in r.signed:
            return signed(v) + ("%" if r.head[i].endswith("%") else "")
        return indian(v, r.places[i]) if r.places[i] else count(v) if not isinstance(v, int) else f"{v:,}"
    return pd.DataFrame([[cell(v, i) for i, v in enumerate(row)] for row in (r.rows if len(r.rows) <= _FEW else r.rows[:_FEW])], columns=r.head)


def _cell(v, places: int) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, date):
        return f"{v:%d/%m/%Y}"
    if isinstance(v, str):
        return f"'{v}" if v[0] in "=+-@\t\r" else v
    return f"{v:.{places}f}" if places else text(v) if isinstance(v, Decimal) else str(v)


def as_csv(r: Report) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(r.head)
    for row in r.rows:                  # text that begins like a formula is kept as text by the sheet that opens it
        w.writerow([_cell(v, p) for v, p in zip(row, r.places)])
    return out.getvalue().encode("utf-8-sig")


def render(desk: Desk, at: Scope, quotes: Quotes, as_of: str) -> None:
    name = scope_name(desk, at)
    render_top_bar(eyebrow="Portfolio", target=name.upper(), status_label="REPORTS")
    a, b, c, d = st.columns([2.2, 1.6, 1.2, 1.2])
    kind = a.selectbox("Report", list(KINDS_OF), key="report")
    if KINDS_OF[kind] == "period":
        with b:
            since, until = period(desk, at, "rep", c, d)
    else:
        since, until = date(1950, 1, 1), b.date_input("As on", value=today(), min_value=date(1950, 1, 1), max_value=today(), key="rep_on", format="DD/MM/YYYY")
    past = until < today()
    if kind in ("Portfolio summary", "Transaction-wise returns", "Holding period"):
        if past:
            quotes, on = quotes_on(desk, at, until)
            as_of = f"{until:%d %b %Y}" + ("" if on is None else " · close" if on == until else f" · close of {on:%d %b}")
        held = desk.holdings(at, quotes, until if past else None)
        if blank := [h.name for h in held if h.source == "cost"]:
            render_notice_rail([{"kind": "info", "title": "No price", "body": f"{len(blank)} stand at cost: the NSE has no price for them on that day, "
                                 "or they have no symbol."}])
    else:
        held, as_of = [], f"{until:%d %b %Y}"
    r = build(kind, desk, at, since, until, held)
    if len(r.rows) <= (1 if r.total else 0):
        render_empty_state("Nothing to report", "There is nothing of this kind in the chosen portfolio and days.", eyebrow=kind)
        return
    families = {f["id"]: f["name"] for f in desk.families()}
    when = f"As on {as_of}" if r.dated == "as on" else f"{since:%d %b %Y} to {until:%d %b %Y}"
    about = [f"Family: {families[scope_family(desk, at)]}", f"Portfolio: {name}", when, "Stocks & ETFs"]
    firm = desk.settings()
    file = f"{kind} " + "".join(ch if ch.isalnum() or ch in " -" else " " for ch in name).strip()

    @st.cache_data(show_spinner=False, max_entries=8, ttl=600)
    def made(what: str, rows: list, head: list, about: list, firm: dict, places: list, total: bool, title: str) -> bytes:
        if what == "xlsx":
            return excel(title, about, firm, (head, rows), ["@" if i == 0 else "#,##0.00" if p else "#,##0.######" for i, p in enumerate(places)], total)
        return pdf(title, about, firm, (head, rows), places, total)

    def buttons() -> None:
        args = (r.rows, r.head, about, firm, r.places, r.total, r.title)
        st.download_button("Excel", made("xlsx", *args), f"{file}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           on_click="ignore")
        if _SOON < len(r.rows) <= _FEW and not st.session_state.get(f"pdf_{file}_{when}_{len(r.rows)}"):     # a long one takes some seconds
            if st.button("Make PDF"):
                st.session_state[f"pdf_{file}_{when}_{len(r.rows)}"] = True
                st.rerun()
        elif len(r.rows) <= _FEW:
            st.download_button("PDF", made("pdf", *args), f"{file}.pdf", "application/pdf", on_click="ignore")
        st.download_button("CSV", as_csv(r), f"{file}.csv", "text/csv", on_click="ignore")

    lines = len(r.rows) - r.total
    render_table_panel(_show(r), key="report-summary", title=r.title, context=when.upper(), meta=f"{lines:,} line{'' if lines == 1 else 's'}",
                       actions=buttons, max_height=720, sign_color_cols=r.signed)
    if len(r.rows) > _FEW:
        st.caption(f"The first {_FEW:,} are shown. Excel and CSV have them all; for a PDF choose a shorter period.")
    if r.note:
        st.caption(r.note)
