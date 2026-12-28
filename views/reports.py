"""Reports: the library, by what each is for; then the one that is opened, made on screen and saved as Excel, PDF or CSV from the same rows."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape

import streamlit as st

from core.ledger import Desk, Scope, text
from core.reports import excel, indian, pdf
from core import performance as pf
from core.statements import EARNED, KINDS_OF, PRICED, TAXED, Report, build
from ui.components import render_empty_state, render_notice_rail
from ui.ledger_table import ledger_table
from ui import usage
from views.common import (NONE, a_year, attempt, card, count, forget, go, n_of, nothing_yet, own_days, percent, period, preset, quiet, quotes_on, scope_family, scope_name, settled, signed, slug, tax_choice, teller, title, today, tone,
                          unpriced, unread, when)
from views.portfolio import Quotes

_SOON = 300                             # lines a PDF is made of at once; a longer one is made when asked for
_FEW = 2000                             # lines drawn on screen, and put into an Excel file at once; a saved file has them all


def _show(r: Report) -> list[list[str]]:
    """The first lines in words, as they are read on screen."""
    def cell(v, i):
        if v is None:
            return "" if r.total else NONE
        if isinstance(v, str):
            return v
        if isinstance(v, date):
            return f"{v:%d %b %Y}"
        if r.head[i] in r.signed:
            return signed(v, r.places[i]) if not r.head[i].endswith("%") else percent(v) if "Gain" in r.head[i] or "gain" in r.head[i] else a_year(v)
        return indian(v, r.places[i]) if r.places[i] else count(v) if not isinstance(v, int) else f"{v:,}"
    return [[cell(v, i) for i, v in enumerate(row)] for row in r.rows[:_FEW]]


#: What a line is read for, most wanted first: the figure that stays beside its name on a phone.
_WANTED = ("Total", "Gain", "Capital gain", "(14) Balance", "Current value", "Closing value", "Value", "XIRR %", "Net amount", "Amount", "Sale consideration", "Purchase Value", "Lower of the two", "Closing quantity", "Quantity")


#: What tells two lines of one name apart, most telling first.
_APART = ("Date", "Bought on", "Pur. date", "Date of Purchase", "Date of Purchase (DD/MM/YYYY)", "If sold now", "Sale date", "Date of Transfer", "Transaction", "Income type", "State", "Portfolio", "Quantity", "Sold on, or today")


def _apart(r: Report, texts: list[list[str]], first: int) -> list[str]:
    """What stands under each name on a phone, where one column is left beside it: enough to tell a share's lines from each other."""
    lines = [k for k in range(len(texts)) if k not in r.strong and not (r.total and k == len(r.rows) - 1)]
    said = {k: () for k in lines}
    for i in (r.head.index(h) for h in _APART if h in r.head):
        if i == first or len({(texts[k][first], said[k]) for k in lines}) == len(lines):
            continue
        more = {k: (*said[k], f"quantity {texts[k][i]}" if r.head[i] == "Quantity" else texts[k][i]) for k in lines}
        if len({(texts[k][first], more[k]) for k in lines}) > len({(texts[k][first], said[k]) for k in lines}):
            said = more
    return [" · ".join(w for w in said.get(k, ()) if w and w != NONE) for k in range(len(texts))]


def _draw(desk: Desk, at: Scope, r: Report) -> tuple[str, str] | None:
    """The report as a table that is searched and sorted, whose shares are doors, and whose lines open on a phone for what does not fit."""
    texts, n = _show(r), len(r.head)
    figure = [r.head[i] in r.signed or bool(r.places[i]) or any(isinstance(row[i], (int, Decimal, float)) for row in r.rows[:50]) for i in range(n)]
    first = next((i for i, h in enumerate(r.head) if h in ("Asset name", "Share", "Name", "Particulars") or h.startswith(("Description", "Name of"))), 0)
    order = [first, *(i for i in range(n) if i != first)]
    numbers = [i for i in order[1:] if figure[i]]
    keep = next((i for w in _WANTED for i in numbers if r.head[i] == w), numbers[-1] if numbers else order[-1])
    columns = [dict(k=str(i), label=r.head[i], num=figure[i] and i != first, keep=i == keep) for i in order]
    ids = {}
    for p in desk.members(at):
        for t in desk.txns(p):
            ids.setdefault(desk.assets()[t.asset]["name"], t.asset)
    rows, apart = [], _apart(r, texts, first)
    for k, (row, words) in enumerate(zip(r.rows, texts)):
        aid = ids.get(str(row[first]).strip())
        rows.append({"id": str(aid) if aid else f"line-{k}", "plain": not aid, "strong": k in r.strong, "cells": {str(i): w for i, w in enumerate(words)}, "when": apart[k],
                     "find": " ".join(str(v) for v in row if isinstance(v, str)),
                     "tone": {str(i): tone(row[i]) for i in range(n) if r.head[i] in r.signed - {"Net"} and isinstance(row[i], (int, float, Decimal))},
                     "sort": {str(i): v.toordinal() if isinstance(v, date) else float(v) for i, v in enumerate(row) if isinstance(v, (date, int, float, Decimal))}})
    foot = rows.pop() if r.total and len(r.rows) <= _FEW else None
    return ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key=f"report_{slug(r.title)}", foot=foot, search="Search" if len(rows) > 12 else "",
                        fixed=bool(r.strong), tall=720)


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
#: The library: what a report is for, and what each tells.
SHELVES: dict[str, dict[str, str]] = {
    "For tax": {
        "Capital gains summary": "The year's gains by rate and section, in the advance tax quarters",
        "Capital gains, ITR format": "Every sale with its cost, grouped as the return asks",
        "Schedule 112A": "Long-term gains on listed shares, line by line, as the schedule has them",
        "Unrealised capital gains": "The gain if all were sold today, and what turns long term next",
        "ClearTax format": "Every sale, as ClearTax takes it in",
        "Winman format": "Every sale, as Winman takes it in",
        "Income summary": "Dividends and tax taken from them, by share",
        "Income, detailed": "Every dividend, on its day",
    },
    "For review": {
        "Advanced performance review": "Each holding in full: cost, value, gain, and its return beside an index",
        "Advanced performance snapshot": "From the opening to the closing value of a period, line by line",
        "Multi-period returns": "Months, quarters or years side by side, for each line",
        "Multi-period returns, detailed": "The same periods for the whole, with purchases, sales and dividends",
        "Annualised return (XIRR)": "Each share's yearly return since it was first bought",
        "Profit and loss summary": "Realised and unrealised gains and dividends, by share",
        "Transaction-wise returns": "Every purchase, sold or held, with what it returned",
        "Historical valuation": "What was held on any past day, at that day's prices",
    },
    "For the record": {
        "Portfolio summary": "What is held, what it cost and what it is worth",
        "Holding period": "Each purchase still held, and for how long",
        "Stock in trade": "At cost or at market, whichever is lower",
        "Transactions": "Every entry of a period",
        "Stock register": "Quantities at the start, received, given, and at the end",
        "Closing balance": "Quantities on a day, to check against a statement",
        "Contract notes": "Each note with its trades",
        "Contract note charges": "Brokerage and every levy, note by note",
    },
}
#: Two are called by a shorter name than the one they are kept under.
_SHORT = {"Advanced performance review": "Performance review", "Advanced performance snapshot": "Performance snapshot"}
_LATELY = 4                             # reports offered again on the library's page


def shown(kind: str) -> str:
    return _SHORT.get(kind, kind)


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


def _ask(desk: Desk, at: Scope, kind: str) -> Asked:
    """The report's choices, in one row."""
    sort = KINDS_OF[kind]
    out = Asked(date(1950, 1, 1), today())
    own = 2 * (sort == "period" and own_days("rep"))        # two boxes more
    by, beside, under = (kind in EARNED and kind in x for x in (
        ("Advanced performance review", "Advanced performance snapshot", "Multi-period returns"), EARNED, EARNED - {"Annualised return (XIRR)"}))
    toggles = kind in TAXED - {"Unrealised capital gains"} or kind in ("Advanced performance review", "Annualised return (XIRR)")
    n = 1 + own + by + beside + under
    with st.container(key="report-choices"):
        cells = iter(st.columns(max(4, n)))
        if sort == "period":
            with next(cells):
                out.since, out.until = period(desk, at, "rep", *((next(cells), next(cells)) if own else (st, st)), more=True, named=True)
        elif sort == "spans":
            _keep_valid("rep_spans", pf.SPANS)
            preset("rep_spans", pf.SPANS[0])
            out.spans = next(cells).selectbox("Periods", pf.SPANS, key="rep_spans")
        else:
            preset("rep_on", today())
            out.until = next(cells).date_input("As on", min_value=date(1950, 1, 1), max_value=today(), key="rep_on", format="DD/MM/YYYY")
        if by:
            _keep_valid("rep_by", pf.BY)
            preset("rep_by", pf.BY[0])
            out.by = next(cells).selectbox("A line for each", pf.BY, key="rep_by")
        if beside:
            names = desk.measures()
            first = desk.benchmark(at, scope_family(desk, at))
            _keep_valid("rep_beside", ["", *names])
            preset("rep_beside", "")
            out.beside = next(cells).selectbox("Compare with", ["", *names], format_func=lambda k: names.get(k, f"Its own: {names[first]}"), key="rep_beside") or first
        if under:
            _keep_valid("rep_under", pf.UNDER)
            preset("rep_under", "Absolute")
            out.yearly = pf.UNDER[next(cells).selectbox("Under a year", list(pf.UNDER), key="rep_under", help="Whether the return of less than a year is told as it is, or as a yearly rate")]
        if kind in TAXED or toggles:
            with st.container(key="report-tax", horizontal=True, gap="medium", vertical_alignment="center"):
                if kind in TAXED:
                    of = settled("report_of", _FUNDS)
                    preset("report_strip", True)
                    out.of = _FUNDS[0] if kind == "Schedule 112A" else of
                    if kind != "Schedule 112A":
                        st.segmented_control("Of", _FUNDS, key="report_of", label_visibility="collapsed")
                    out.stripping = kind == "Unrealised capital gains" or st.toggle("Bonus stripping", key="report_strip", help="A loss on shares bought within "
                        "three months before a bonus and sold within nine months after it is set aside, and joins the cost of the bonus shares.")
                elif kind == "Advanced performance review":
                    preset("rep_split", False)
                    out.split = st.toggle(f"Open each to its {pf.INSIDE[out.by].lower()}s", key="rep_split")
                else:
                    preset("rep_every", False)
                    out.every = st.toggle("Include what was sold out", key="rep_every")
    return out


# ── making ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _make(desk: Desk, at: Scope, kind: str, ask: Asked, quotes: Quotes, as_of: str) -> Done:
    """The one way a report is made: for the screen, for a file and for a batch."""
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=today())
    if kind in EARNED:
        spans = pf.spans(ask.spans, begun, today()) if KINDS_OF[kind] == "spans" else [("", max(ask.since, begun), ask.until)]
        days = sorted({d for _, a, b in spans for d in (b, *([a - timedelta(days=1)] if a > begun else []))})
        told = teller(desk, at, quotes, days, ask.beside, by=ask.by, split=ask.split, yearly=ask.yearly)
        since, until = min(a for _, a, _ in spans), max(b for _, _, b in spans)      # the heading tells the whole of it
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
        return excel(shown(r.title), about, firm, (r.head, r.rows), ["@" if i == 0 else "#,##0.00" if p else "#,##0.######" for i, p in enumerate(r.places)], r.total, r.strong)
    return pdf(shown(r.title), about, firm, (r.head, r.rows), r.places, r.total, r.strong)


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
            z.writestr(f"{_safe(name)} {pid}/{_safe(shown(kind))}.xlsx", _file("xlsx", done.report, about, firm))
            if len(done.report.rows) <= _FEW:
                z.writestr(f"{_safe(name)} {pid}/{_safe(shown(kind))}.pdf", _file("pdf", done.report, about, firm))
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
    if kind not in KINDS_OF:
        return
    st.session_state["report"] = kind
    forget(*_DATES)
    for k, v in choices.items():
        if k in _DATES:
            st.session_state[k] = date.fromisoformat(v)
        elif k in _KEEPS:
            st.session_state[k] = v


def _back() -> None:
    st.session_state["report"] = None


def _settings(desk: Desk, kind: str) -> None:
    """The choices of this report that were given a name, and the present ones to be given one."""
    with st.popover("Saved settings"):
        mine = desk.saved(kind)
        for s in mine:
            with st.container(key=f"kept-{s['id']}", horizontal=True, vertical_alignment="center"):
                st.button(s["name"], key=f"use_{s['id']}", on_click=_take_up, args=(kind, s["choices"]))
                if st.button("Remove", key=f"drop_{s['id']}", type="tertiary"):
                    attempt(lambda s=s: desk.forget_choices(s["id"]) or True, "Removed")
        if not mine:
            st.caption("None yet for this report.")
        name = st.text_input("Save these choices as", key=f"keep_name_{kind}", placeholder="A name", help="One that has this name already is replaced.")
        if st.button("Save settings"):
            if not name.strip():
                return st.error("Give them a name.")
            attempt(lambda: desk.save_choices(kind, name, _choices()) or True, "Settings saved")


# ── the library ──────────────────────────────────────────────────────────────────────────────────────────────────────
def lately(made: list[dict], n: int = _LATELY) -> list[dict]:
    """The latest of each report with the same choices."""
    out: dict[tuple, dict] = {}
    for m in made:
        if m["report"] in KINDS_OF:
            out.setdefault((m["report"], json.dumps(m["choices"], sort_keys=True)), m)
    return list(out.values())[:n]


def _days_of(m: dict) -> str:
    """The days one of *Used lately* opens on, as short as they can be said: those of its choice, which move on with the calendar."""
    of, sort = m["choices"].get("rep_period"), KINDS_OF[m["report"]]
    if sort == "spans":
        return str(m["choices"].get("rep_spans", pf.SPANS[0])).split(":")[0]
    if sort == "as on":
        return m["days"] if "rep_on" in m["choices"] else "Today"
    return of if of and of != "Own dates" else m["days"]


def _again(m: dict) -> dict:
    """The choices of a report as it was made: on the very days its line names, whatever today is."""
    out, days = dict(m["choices"]), [datetime.strptime(d, "%d %b %Y").date().isoformat() for d in re.findall(r"\d{2} [A-Z][a-z]{2} \d{4}", m["days"])]
    sort = KINDS_OF[m["report"]]
    if sort == "period" and len(days) == 2:
        out |= {"rep_period": "Own dates", "rep_from": days[0], "rep_to": days[1]}
    elif sort == "as on" and days:
        out["rep_on"] = days[0]
    return out


def _library(desk: Desk, at: Scope) -> None:
    taxed = at[0] != "strategy"         # tax is worked out on whole accounts
    title("Reports", f"{sum(taxed or k not in TAXED for s in SHELVES.values() for k in s)} reports on {escape(scope_name(desk, at))}, each to read here or save as Excel, PDF or CSV.")
    made, saved = desk.made(), [s for s in desk.saved() if s["report"] in KINDS_OF]
    if not taxed:
        made, saved = [m for m in made if m["report"] not in TAXED], [s for s in saved if s["report"] not in TAXED]
    recent = lately(made)
    if recent or saved:
        with st.container(key="report-lately", horizontal=True, gap="small", vertical_alignment="center"):
            if recent:
                st.markdown('<div class="quiet">Used lately</div>', unsafe_allow_html=True, width="content")
            for i, m in enumerate(recent):
                st.button(f"{shown(m['report'])} · {_days_of(m)}", key=f"log_{i}", on_click=_take_up, args=(m["report"], m["choices"]))
            if len(made) > len(recent):
                with st.popover("All downloads"):
                    for i, m in enumerate(made[:15]):
                        if m["report"] in KINDS_OF:
                            st.button(f"{shown(m['report'])} · {m['place']} · {m['days']} · {when(m['at'])}", key=f"made_{i}", on_click=_take_up, args=(m["report"], _again(m)), type="tertiary")
                    st.caption("Each opens on those days, with its settings. Its figures are worked out afresh, for the portfolio now on screen.")
            if saved:
                st.markdown('<div class="quiet">Saved</div>', unsafe_allow_html=True, width="content")
            for s in saved[:6]:
                st.button(f"{s['name']} · {shown(s['report'])}", key=f"saved_{s['id']}", on_click=_take_up, args=(s["report"], s["choices"]))
    with st.container(key="report-shelves"):
        for place, (shelf, kinds) in zip(st.columns(len(SHELVES), gap="small"), SHELVES.items()):
            some = {k: about for k, about in kinds.items() if taxed or k not in TAXED}
            with place, card(f"shelf-{slug(shelf)}", shelf):
                pressed = ledger_table([dict(k="name", label="")], [{"id": "all", "label": "", "cells": {}, "rows": [{"id": k, "cells": {"name": [shown(k), about]}} for k, about in some.items()]}],
                                       key=f"shelf_{slug(shelf)}", tall=900, fold=0)
            if len(some) < len(kinds):
                place.caption("Capital gains are worked out on whole accounts, so their reports are made for portfolios, not for a strategy.")
            if pressed:
                st.session_state["report"] = pressed[1]
                st.rerun()


# ── one report ───────────────────────────────────────────────────────────────────────────────────────────────────────
def render(desk: Desk, at: Scope, quotes: Quotes, as_of: str) -> None:
    kind = st.session_state.get("report")
    if kind not in KINDS_OF or at[0] == "strategy" and kind in TAXED:
        st.session_state["report"] = None
        return _library(desk, at)
    name = scope_name(desk, at)
    with st.container(key="ledger-back", horizontal=True, vertical_alignment="center", gap="small"):
        st.button("Reports", icon=":material/arrow_back:", type="tertiary", key="to_reports", on_click=_back)
    with st.container(key="report-head", horizontal=True, vertical_alignment="bottom", gap="small"):
        with st.container(key="report-title", width="stretch"):
            title(shown(kind), f"{next(k[kind] for k in SHELVES.values() if kind in k)}.")
        _settings(desk, kind)
        save = st.container(key="report-save")
    ask = _ask(desk, at, kind)
    done = _make(desk, at, kind, ask, quotes, as_of)
    r = done.report
    if done.unread:
        render_notice_rail(unread(done.unread))
    quiet(desk, *_notes(desk, at, kind, ask, done))
    if _empty(r) and not any(desk.txns(p) for p in desk.members(at)):
        return nothing_yet(desk, at)
    if _empty(r):
        render_empty_state("Nothing to report", _why_empty(desk, at, kind, ask))
        return
    about, days = _heading(desk, at, name, r, ask, done)
    lines = len(r.rows) - r.total - len(r.strong)
    said = [f"The first {_FEW:,} are shown. Excel and CSV have them all; for a PDF choose a shorter period."] * (len(r.rows) > _FEW) + [escape(r.note)] * bool(r.note)
    with card("report", days or shown(r.title), meta=f"{lines:,} line{'' if lines == 1 else 's'}", note=" ".join(said)):
        chosen = _draw(desk, at, r)
    with save, st.popover("Download", type="primary", icon=":material/download:"):
        _download(desk, at, kind, ask, quotes, as_of, name, r, about, days)
    if chosen and chosen[1].isdigit():
        go("holdings", holding=int(chosen[1]), tab_share="Overview")


def _why_empty(desk: Desk, at: Scope, kind: str, ask: Asked) -> str:
    """Why there is no line, and what would give one."""
    if kind == "Stock in trade" and not any(desk.portfolio(p)["trading"] for p in desk.members(at)):
        return "It is for portfolios kept for trading, and none of these is. A portfolio is marked so in Settings: open it there."
    begun = min(t.date for p in desk.members(at) for t in desk.txns(p))
    if ask.until < begun:
        return f"The record begins on {begun:%d %b %Y}. Choose later days."
    what = {"Contract notes": "Nothing was bought or sold in these days.",
            "Contract note charges": "No charges are recorded in these days. They come with a broker's file, or are entered; MProfit's export has none of its own."}.get(kind, "There is nothing of this kind.")
    return f"{what} {'Choose a longer period.' if KINDS_OF[kind] == 'period' else 'Choose another day.' if KINDS_OF[kind] == 'as on' else ''}".strip()


def _notes(desk: Desk, at: Scope, kind: str, ask: Asked, done: Done) -> tuple[list[str], str]:
    """What the report is without, and the button to where it is mended."""
    said, cure = [], ""
    if kind in TAXED and KINDS_OF[kind] == "period" and (missing := [m for m in desk.unmatched(at) if ask.since <= m["date"] <= ask.until]):
        names = list(dict.fromkeys(m["asset"] for m in missing))
        said.append(f"Sold with no purchase on record, so not counted: {', '.join(escape(n) for n in names[:3])}{f' and {len(names) - 3} more' if len(names) > 3 else ''}.")
        cure = "Resolve"
    if kind in TAXED and (trading := [desk.portfolio(p)["name"] for p in desk.members(at) if desk.portfolio(p)["trading"]]):
        said.append(f"{escape(', '.join(trading))}: kept for trading, so its profit is business income and is not here.")
    if done.others:
        said.append(f"{done.others} gold, debt or overseas fund{'' if done.others == 1 else 's'} {'is' if done.others == 1 else 'are'} taxed otherwise, and shown apart.")
    if n := len(done.blank):
        said.append(f"{n_of(n, 'holding')} stand{'s' if n == 1 else ''} at cost, with no price known on that day.")
    return said, cure


def _download(desk: Desk, at: Scope, kind: str, ask: Asked, quotes: Quotes, as_of: str, name: str, r: Report, about: list[str], days: str) -> None:
    """One button for each kind of file, and one for a file of each portfolio."""
    firm, file = desk.settings(), f"{_safe(shown(kind))} {_safe(name)}"

    @st.cache_data(show_spinner=False, max_entries=8, ttl=600)
    def made(what: str, rows: list, head: list, about: list, firm: dict, places: list, total: bool, title: str, strong: set) -> bytes:
        return _file(what, Report(title, head, rows, places, total, strong=strong), about, firm)

    def noted(what: str) -> None:
        usage.event("export", "ok", f"{shown(kind)} as {what}")
        desk.note_made(datetime.now(timezone.utc).strftime(_STAMP), kind, name, days, _choices())
    args = (r.rows, r.head, about, firm, r.places, r.total, r.title, r.strong)
    for what, word, soon, most, mime in (("xlsx", "Excel", _FEW, None, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), ("pdf", "PDF", _SOON, _FEW, "application/pdf")):
        mark = f"{what}_{file}_{days}_{len(r.rows)}"
        if most and len(r.rows) > most:
            continue
        if len(r.rows) > soon and not st.session_state.get(mark):       # a long one takes some seconds
            if st.button(f"Make the {word}", type="tertiary", width="stretch"):
                st.session_state[mark] = True
                st.rerun()
        else:
            long = len(r.rows) > soon                                   # it was asked for: said while it is made, and that it is there
            with st.spinner(f"Making the {word}") if long else nullcontext():
                data = made(what, *args)
            st.download_button(f"Save the {word}" if long else word, data, f"{file}.{what}", mime, on_click=noted, args=(word,), type="tertiary", width="stretch")
    st.download_button("CSV", as_csv(r), f"{file}.csv", "text/csv", on_click=noted, args=("CSV",), type="tertiary", width="stretch")
    if len(desk.members(at)) < 2:
        return
    mark = json.dumps([at, kind, days, vars(ask)], default=str)
    ready = st.session_state.get("_batch")
    if ready and ready[0] == mark:
        st.download_button(f"Save the zip: {ready[2]} portfolio{'' if ready[2] == 1 else 's'}", ready[1], f"{file}.zip", "application/zip", on_click=noted, args=("a zip",), type="tertiary", width="stretch")
    elif st.button("One for each portfolio, in a zip", key="batch", type="tertiary", width="stretch", help="An Excel and a PDF file for every portfolio in view."):
        with st.spinner("Making them"):
            st.session_state["_batch"] = (mark, *_batch(desk, at, kind, ask, quotes, as_of))
        st.rerun()
