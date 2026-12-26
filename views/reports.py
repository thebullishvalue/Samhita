"""Reports: chosen, made on screen, then saved as Excel, PDF or CSV from the same rows."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape

import pandas as pd
import streamlit as st

from core.ledger import Desk, Scope, text
from core.reports import excel, indian, pdf
from core import performance as pf
from core.statements import EARNED, GROUPS, KINDS_OF, PRICED, TAXED, Report, build
from ui.components import render_empty_state, render_notice_rail, render_table_panel
from views.common import (NONE, a_year, attempt, count, percent, period, preset, quotes_on, scope_family, scope_name, signed, tax_choice, teller, title, today, unpriced, unread, when)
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
            return signed(v) if not r.head[i].endswith("%") else percent(v) if "Gain" in r.head[i] or "gain" in r.head[i] else a_year(v)
        return indian(v, r.places[i]) if r.places[i] else count(v) if not isinstance(v, int) else f"{v:,}"
    return pd.DataFrame([[cell(v, i) for i, v in enumerate(row)] for row in (r.rows if len(r.rows) <= _FEW else r.rows[:_FEW])], columns=r.head)


def _cell(v, places: int) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, date):
        return f"{v:%d/%m/%Y}"
    if isinstance(v, str):
        return f"'{v}" if v[0] in "=+-@\t\r" else v
    return f"{v:z.{places}f}" if places else text(v) if isinstance(v, Decimal) else str(v)


def as_csv(r: Report) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(r.head)
    for row in r.rows:                  # text that begins like a formula is kept as text by the sheet that opens it
        w.writerow([_cell(v, p) for v, p in zip(row, r.places)])
    return out.getvalue().encode("utf-8-sig")


_FUNDS = ["Shares and equity funds", "Gold, debt and overseas funds"]
#: Names too long for the box they are chosen in.
_SHORT = {"Advanced performance review": "Performance review", "Advanced performance snapshot": "Performance snapshot",
          "Multi-period returns, detailed": "Multi-period, detailed"}
#: What a saved setting keeps, beside the period: the widgets' own keys.
_KEEPS = ("rep_period", "report_of", "report_strip", "rep_by", "rep_split", "rep_under", "rep_every", "rep_spans", "rep_beside")
_DATES = ("rep_from", "rep_to", "rep_on")
_STAMP = "%Y-%m-%dT%H:%M:%S+00:00"


@dataclass
class Asked:
    """What was chosen for a report."""
    since: date
    until: date
    of: str = _FUNDS[0]
    stripping: bool = True
    by: str = "Share"
    split: bool = False
    yearly: bool = False
    every: bool = False
    spans: str = pf.SPANS[0]
    beside: str = ""


@dataclass
class Done:
    """A report that was made, and what is to be said about it."""
    report: Report
    as_of: str
    of: str = "Stocks & ETFs"
    blank: list[str] = field(default_factory=list)
    others: int = 0
    unread: list[date] = field(default_factory=list)


# ── choosing ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _keep_valid(key: str, options) -> None:
    """A kept choice that is no longer offered is dropped, not an error."""
    if key in st.session_state and st.session_state[key] not in options:
        st.session_state.pop(key)


def _ask(desk: Desk, at: Scope, kind: str, b, c, d) -> Asked:
    sort = KINDS_OF[kind]
    out = Asked(date(1950, 1, 1), today())
    if sort == "period":
        with b:
            out.since, out.until = period(desk, at, "rep", c, d, more=True)
    elif sort == "spans":
        _keep_valid("rep_spans", pf.SPANS)
        out.spans = b.selectbox("Periods", pf.SPANS, key="rep_spans")
    else:
        preset("rep_on", today())
        out.until = b.date_input("As on", min_value=date(1950, 1, 1), max_value=today(), key="rep_on", format="DD/MM/YYYY")
    if kind in TAXED:
        preset("report_of", _FUNDS[0])
        preset("report_strip", True)
        with st.container(key="report-tax", horizontal=True, gap="medium", vertical_alignment="center"):
            out.of = _FUNDS[0] if kind == "Schedule 112A" else st.segmented_control("Of", _FUNDS, key="report_of",
                                                                                    label_visibility="collapsed") or _FUNDS[0]
            out.stripping = kind == "Unrealised capital gains" or st.toggle("Bonus stripping", key="report_strip", help="A loss on shares bought within "
                "three months before a bonus and sold within nine months after it is set aside, and joins the cost of the bonus shares.")
    if kind in EARNED:
        names = desk.measures()
        first = desk.benchmark(at, scope_family(desk, at))
        _keep_valid("rep_beside", ["", *names])
        _keep_valid("rep_by", pf.BY)
        one, two, three = st.columns(3)
        if kind in ("Advanced performance review", "Advanced performance snapshot", "Multi-period returns"):
            out.by = one.selectbox("A line for each", pf.BY, key="rep_by")
        got = two.selectbox("Beside", ["", *names], format_func=lambda k: names.get(k, f"Its benchmark: {names[first]}"), key="rep_beside")
        out.beside = got or first
        if kind != "Annualised return (XIRR)":
            out.yearly = pf.UNDER[three.selectbox("Returns under a year", list(pf.UNDER), key="rep_under")]
        if kind == "Advanced performance review":
            out.split = st.toggle(f"Open each to its {pf.INSIDE[out.by].lower()}s", key="rep_split")
        if kind == "Annualised return (XIRR)":
            out.every = st.toggle("With what was sold out", key="rep_every")
    return out


# ── making ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _make(desk: Desk, at: Scope, kind: str, ask: Asked, quotes: Quotes, as_of: str) -> Done:
    """The one way a report is made: for the screen, for a file and for a batch."""
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=today())
    if kind in EARNED:
        spans = pf.spans(ask.spans, begun, today()) if KINDS_OF[kind] == "spans" else [("", max(ask.since, begun), ask.until)]
        days = sorted({d for _, a, b in spans for d in (b, *([a - timedelta(days=1)] if a > begun else []))})
        told = teller(desk, at, quotes, days, ask.beside, by=ask.by, split=ask.split, yearly=ask.yearly)
        since, until = spans[0][1], spans[-1][2]
        if since > until:
            return Done(Report(kind, ["Name"], [], [0], total=False), f"{until:%d %b %Y}")
        r = {"Advanced performance review": lambda: pf.review(desk, at, since, until, told), "Advanced performance snapshot": lambda: pf.snapshot(desk, at, since, until, told),
             "Multi-period returns": lambda: pf.many(desk, at, spans, told), "Multi-period returns, detailed": lambda: pf.many_detailed(desk, at, spans, told),
             "Annualised return (XIRR)": lambda: pf.yearly_returns(desk, at, until, told, ask.every)}[kind]()
        if KINDS_OF[kind] == "spans":
            ask.since, ask.until = since, until
        return Done(r, as_of if until >= today() else f"{until:%d %b %Y}", blank=unpriced(told, days), unread=told.unread)
    past, how, others, kinds = ask.until < today(), None, 0, {}
    if kind in TAXED:
        how, kinds = tax_choice(desk, at, ask.of == _FUNDS[0], ask.stripping)
    blank: list[str] = []
    lost: list[date] = []
    if kind in PRICED:
        if past:
            quotes, on = quotes_on(desk, at, ask.until)
            as_of = f"{ask.until:%d %b %Y}" + ("" if on is None else " · close" if on == ask.until else f" · close of {on:%d %b}")
            lost = [ask.until] if on is None else []
        held = desk.holdings(at, quotes, ask.until if past else None)
        blank = [h.name for h in held if h.source == "cost"] if not lost else []
    else:
        held, as_of = [], f"{ask.until:%d %b %Y}"
    r = build(kind, desk, at, ask.since, ask.until, held, how)
    if how and how.equity and kind != "Schedule 112A":
        others = len({m.asset for p in desk.members(at) for m in desk.book(p, ask.until).matches if m.sold >= ask.since and kinds.get(m.asset) != "EQUITY"}
                     if KINDS_OF[kind] == "period" else {h.asset for h in held if kinds.get(h.asset) != "EQUITY"})
    return Done(r, as_of, "Stocks & ETFs" if how is None else "Shares and equity funds" if how.equity else "Gold, silver, debt and overseas funds", blank, others, lost)


def _empty(r: Report) -> bool:
    return len(r.rows) <= (1 if r.total else 0)


def _heading(desk: Desk, at: Scope, name: str, r: Report, ask: Asked, done: Done) -> tuple[list[str], str]:
    families = {f["id"]: f["name"] for f in desk.families()}
    days = f"As on {done.as_of}" if r.dated == "as on" else f"{ask.since:%d %b %Y} to {ask.until:%d %b %Y}"
    return [f"Family: {families[scope_family(desk, at)]}", f"Portfolio: {name}", days, done.of], days


def _file(what: str, r: Report, about: list[str], firm: dict) -> bytes:
    if what == "xlsx":
        return excel(r.title, about, firm, (r.head, r.rows), ["@" if i == 0 else "#,##0.00" if p else "#,##0.######" for i, p in enumerate(r.places)], r.total, r.strong)
    return pdf(r.title, about, firm, (r.head, r.rows), r.places, r.total, r.strong)


def _safe(words: str) -> str:
    return " ".join("".join(ch if ch.isalnum() or ch in " -" else " " for ch in words).split())


def _batch(desk: Desk, at: Scope, kind: str, ask: Asked, quotes: Quotes, as_of: str) -> tuple[bytes, int]:
    """The report for each portfolio by itself, as Excel and PDF, in one zip."""
    out, n, firm = io.BytesIO(), 0, desk.settings()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for pid in desk.members(at):
            mine = Asked(**vars(ask))
            place, name = ("portfolio", pid), desk.portfolio(pid)["name"]
            done = _make(desk, place, kind, mine, quotes, as_of)
            if _empty(done.report):
                continue
            about, _ = _heading(desk, place, name, done.report, mine, done)
            n += 1
            z.writestr(f"{_safe(name)} {pid}/{_safe(kind)}.xlsx", _file("xlsx", done.report, about, firm))
            if len(done.report.rows) <= _FEW:
                z.writestr(f"{_safe(name)} {pid}/{_safe(kind)}.pdf", _file("pdf", done.report, about, firm))
    return out.getvalue(), n


# ── saved settings, and the log ──────────────────────────────────────────────────────────────────────────────────────
def _choices() -> dict:
    """The present choices, as they can be written down. Own dates are kept only where they are in use."""
    got = {k: st.session_state[k] for k in _KEEPS if k in st.session_state}
    for k in _DATES:
        if isinstance(v := st.session_state.get(k), date) and (k == "rep_on") != (got.get("rep_period") == "Own dates") and not (k == "rep_on" and v == today()):
            got[k] = v.isoformat()
    return got


def _take_up(kind: str, choices: dict) -> None:
    """Put a saved setting back, before the widgets are drawn."""
    group = next((g for g, kinds in GROUPS.items() if kind in kinds), None)
    if group is None:
        return
    st.session_state["report_group"], st.session_state[f"report_{group}"] = group, kind
    for k in _DATES:
        st.session_state.pop(k, None)
    for k, v in choices.items():
        if k in _DATES:
            st.session_state[k] = date.fromisoformat(v)
        elif k in _KEEPS:
            st.session_state[k] = v


def _kept(desk: Desk, kind: str) -> None:
    with st.container(key="report-kept", horizontal=True, gap="small"):
        with st.popover("Saved settings"):
            mine = desk.saved(kind)
            for s in mine:
                with st.container(key=f"kept-{s['id']}", horizontal=True, vertical_alignment="center"):
                    st.button(s["name"], key=f"use_{s['id']}", on_click=_take_up, args=(kind, s["choices"]))
                    if st.button("Remove", key=f"drop_{s['id']}", type="tertiary"):
                        attempt(lambda s=s: desk.forget_choices(s["id"]) or True, "Removed")
            if not mine:
                st.caption("None yet for this report.")
            name = st.text_input("Save the present choices as", key=f"keep_name_{kind}", placeholder="A name; one that is there is replaced")
            if st.button("Save settings", type="primary", disabled=not name.strip()):
                attempt(lambda: desk.save_choices(kind, name, _choices()) or True, "Settings saved")
        with st.popover("Report log"):
            log = desk.made()[:15]
            if not log:
                st.caption("The reports you download are listed here, to make again.")
            for i, m in enumerate(log):
                st.button(f"{m['report']} · {m['place']} · {m['days']} · {when(m['at'])}", key=f"log_{i}", on_click=_take_up, args=(m["report"], m["choices"]))
            if log:
                st.caption("Choosing one brings its settings back. The figures are worked out afresh, for the portfolio now on screen.")


def render(desk: Desk, at: Scope, quotes: Quotes, as_of: str) -> None:
    name = scope_name(desk, at)
    n = sum(len(v) for v in GROUPS.values())
    title("Reports", f"{n} reports, for {escape(name)}. Choose the kind, then the report, then its days.")
    groups = [g for g in GROUPS if at[0] != "strategy" or g not in ("Capital gains", "Tax software")]
    _keep_valid("report_group", groups)
    g, a, b, c, d = st.columns([1.5, 2.4, 1.6, 1, 1])
    group = g.selectbox("Kind", groups, key="report_group")
    kind = a.selectbox("Report", list(GROUPS[group]), key=f"report_{group}", format_func=lambda k: _SHORT.get(k, k))
    ask = _ask(desk, at, kind, b, c, d)
    _kept(desk, kind)
    if at[0] == "strategy":
        st.caption("Tax is worked out on whole accounts, so its reports are made for portfolios, not for a strategy.")
    if kind in TAXED and (trading := [desk.portfolio(p)["name"] for p in desk.members(at) if desk.portfolio(p)["trading"]]):
        st.caption(f"{', '.join(trading)}: kept for trading, so its profit is business income and is not here.")
    done = _make(desk, at, kind, ask, quotes, as_of)
    r, others = done.report, done.others
    if done.unread:
        render_notice_rail(unread(done.unread))
    if done.blank:
        render_notice_rail([{"kind": "info", "title": "No price", "body": f"{len(done.blank)} stand at cost: the NSE has no price for them on that day, "
                             "or they have no symbol."}])
    if others:
        st.caption(f"{others} gold, debt or overseas fund{'' if others == 1 else 's'} {'is' if others == 1 else 'are'} taxed otherwise, and shown apart.")
    if kind in TAXED and KINDS_OF[kind] == "period":
        if missing := [m for m in desk.unmatched(at) if ask.since <= m["date"] <= ask.until]:
            names = list(dict.fromkeys(m["asset"] for m in missing))
            render_notice_rail([{"kind": "warning", "title": "Sales with no purchase", "body": f"{', '.join(escape(n) for n in names[:5])}"
                                 f"{f' and {len(names) - 5} more' if len(names) > 5 else ''}: sold with no purchase recorded, so not counted here. Enter the "
                                 "purchase, or the IPO allotment, from Holdings."}])
    if _empty(r):
        render_empty_state("Nothing to report", "There is nothing of this kind in the chosen portfolio and days.", eyebrow=kind)
        return
    about, days = _heading(desk, at, name, r, ask, done)
    firm = desk.settings()
    file = f"{kind} {_safe(name)}"

    @st.cache_data(show_spinner=False, max_entries=8, ttl=600)
    def made(what: str, rows: list, head: list, about: list, firm: dict, places: list, total: bool, title: str, strong: set) -> bytes:
        return _file(what, Report(title, head, rows, places, total, strong=strong), about, firm)

    def noted() -> None:
        desk.note_made(datetime.now(timezone.utc).strftime(_STAMP), kind, name, days, _choices())

    def buttons() -> None:
        args = (r.rows, r.head, about, firm, r.places, r.total, r.title, r.strong)
        st.download_button("Excel", made("xlsx", *args), f"{file}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click=noted)
        if _SOON < len(r.rows) <= _FEW and not st.session_state.get(f"pdf_{file}_{days}_{len(r.rows)}"):     # a long one takes some seconds
            if st.button("Make PDF"):
                st.session_state[f"pdf_{file}_{days}_{len(r.rows)}"] = True
                st.rerun()
        elif len(r.rows) <= _FEW:
            st.download_button("PDF", made("pdf", *args), f"{file}.pdf", "application/pdf", on_click=noted)
        st.download_button("CSV", as_csv(r), f"{file}.csv", "text/csv", on_click=noted)

    lines = len(r.rows) - r.total - len(r.strong)
    render_table_panel(_show(r), key="report-summary", title=r.title, context=days.upper(), meta=f"{lines:,} line{'' if lines == 1 else 's'}",
                       actions=buttons, max_height=720, sign_color_cols=r.signed)
    if len(r.rows) > _FEW:
        st.caption(f"The first {_FEW:,} are shown. Excel and CSV have them all; for a PDF choose a shorter period.")
    if r.note:
        st.caption(r.note)
    if len(desk.members(at)) > 1:
        _batch_box(desk, at, kind, ask, quotes, as_of, name, days, noted)


def _batch_box(desk: Desk, at: Scope, kind: str, ask: Asked, quotes: Quotes, as_of: str, name: str, days: str, noted) -> None:
    mark = json.dumps([at, kind, days, vars(ask)], default=str)
    ready = st.session_state.get("_batch")
    with st.container(key="report-batch", horizontal=True, gap="small", vertical_alignment="center"):
        if ready and ready[0] == mark:
            st.download_button(f"Download the zip: {ready[2]} portfolio{'' if ready[2] == 1 else 's'}", ready[1], f"{_safe(kind)} {_safe(name)}.zip", "application/zip",
                               type="primary", on_click=noted)
        elif st.button("Batch: this report for each portfolio", help="One zip, with an Excel and a PDF file for every portfolio in view."):
            with st.spinner("Making them"):
                st.session_state["_batch"] = (mark, *_batch(desk, at, kind, ask, quotes, as_of))
            st.rerun()
