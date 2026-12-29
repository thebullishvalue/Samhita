"""The working screen: what is held, each holding's transactions, and entering or correcting them."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from html import escape

import streamlit as st

from core import tax
from core.engine import FAIR_DAY, INCOME, PURCHASES, SALES, ZERO
from core.strategy import CHOSEN
from core.ledger import KINDS, Desk, EntryError, Holding, Scope, dec, text
from ui.components import render_empty_state, render_kpi_strip, render_notice_rail
from ui.ledger_table import ledger_table
from ui import usage
from views.common import (LISTS, NONE, REFUSALS, a_year, apart, attempt, card, count, dated, day_of, forget, go, kinds, money, n_of, nothing_yet, own_days, percent, period, preset, rate, rupees, scope_family, scope_name, settled, signed, today, tabs, title, tone, writable, year_start)

Quotes = dict[str, tuple[float, float]]

_COLUMNS = [
    dict(k="name", label="Holding"), dict(k="qty", label="Quantity", sub="Average price", num=True),
    dict(k="cost", label="Invested", num=True), dict(k="price", label="Price", num=True),
    dict(k="today", label="Today", num=True), dict(k="gain", label="Unrealised gain", num=True),
    dict(k="value", label="Current value", sub="Weight", num=True, keep=True, under="gain"),
]
_MENU = [
    dict(id="register", label="View transactions"), dict(id="trade", label="Buy or sell", when="write"),
    dict(label="Other transactions", when="write"), dict(id="add:BONUS", label="Bonus received", when="write"),
    dict(id="add:SPLIT", label="Split", when="write"), dict(id="add:DIVIDEND", label="Dividend", when="write"), dict(id="actions", label="Corporate actions", when="write"),
    dict(id="add:DEMERGER", label="Demerger", when="write"), dict(id="add:MERGER", label="Merger", when="write"),
    dict(id="add:TRANSFER_OUT", label="Transfer to another portfolio", when="write"), dict(id="add:", label="Any other", when="write"),
    dict(label="Share", when="write"), dict(id="price", label="Set price", when="price"), dict(id="share", label="Correct name or symbol", when="write"),
]
#: How the list may be grouped. MProfit has it by asset class.
_GROUPED = {"kind": "By kind", "portfolio": "By portfolio", "person": "By person", "": "Not grouped"}


def _figures(h: Holding, today_known: bool, whole: Decimal) -> tuple[dict, dict, dict, dict]:
    before = h.value - h.today
    cells = {
        "qty": [count(h.qty), money(h.average)], "cost": money(h.cost),
        "price": [money(h.price), {"hand": "set by hand", "cost": "at cost"}.get(h.source, "")] if h.price is not None else [NONE, "at cost"],
        "today": [signed(h.today), percent(rate(h.today, before))] if today_known else NONE,
        "gain": [signed(h.gain), percent(rate(h.gain, h.cost))], "value": [money(h.value), f"{float(rate(h.value, whole) or 0):.1f}%"],
    }
    sort = {"qty": float(h.qty), "cost": float(h.cost), "price": float(h.price or 0), "today": float(h.today), "gain": float(h.gain),
            "value": float(h.value)}
    tip = {"value": f"XIRR {a_year(h.xirr * 100)}"} if h.xirr is not None and h.qty else {}
    return cells, sort, {"today": tone(h.today), "gain": tone(h.gain)}, tip


def _sum(name: str, held: list[Holding]) -> Holding:
    return Holding(0, name, "", "", ZERO, sum((h.cost for h in held), ZERO), value=sum((h.value for h in held), ZERO), today=sum((h.today for h in held), ZERO))


def grouped(desk: Desk, held: list[Holding], by: str) -> list[tuple[str, list[Holding]]]:
    """(heading, what stands under it), the heading with most in it first. By portfolio or person, a share stands under each that holds it, with its own part."""
    out: dict[str, list[Holding]] = {}
    if by in ("portfolio", "person"):
        for h in held:
            for part in h.parts:
                p = desk.portfolio(part.portfolio)
                out.setdefault(p["name"] if by == "portfolio" else p["entity"] or "No person set", []).append(part)
    elif by == "kind":
        kind = kinds(desk)
        for h in held:
            out.setdefault(kind[h.asset], []).append(h)
    elif held:
        out[""] = held
    return sorted(out.items(), key=lambda x: -sum(h.value for h in x[1]))


def _old(desk: Desk, at: Scope) -> set[int]:
    """The shares held here by 31 January 2018. Tax asks for that day's price, and only for these."""
    return {t.asset for p in desk.members(at) for t in desk.txns(p) if (t.acquired or t.date) <= FAIR_DAY}


def table(desk: Desk, held: list[Holding], at: Scope, by: str = "", key: str = "holdings", session: date | None = None) -> tuple[str, str] | None:
    names = {p: desk.portfolio(p)["name"] for p in desk.members(at)}
    can_write = bool({p["id"] for p in writable(desk)} & set(desk.members(at)))      # a locked portfolio takes nothing new
    total = _sum("Total", held)
    old = _old(desk, at)
    groups = []
    for name, mine in grouped(desk, held, by):
        rows = []
        for h in mine:
            cells, sort, tones, tip = _figures(h, h.prev is not None, total.value)
            kids = []
            if len(h.parts) > 1:
                for part in h.parts:
                    k_cells, _, k_tones, _ = _figures(part, part.prev is not None, total.value)
                    kids.append({"id": f"{h.asset}-{part.portfolio}", "cells": {**k_cells, "name": names[part.portfolio]}, "tone": k_tones})
            rows.append({"id": str(h.asset), "cells": {**cells, "name": [h.name, h.symbol]}, "sort": sort, "tone": tones, "tip": tip,
                         "find": f"{h.name} {h.symbol}", "kids": kids,
                         "can": ["write", *(["price"] if h.asset in old or h.qty and h.source != "market" else [])] if can_write else []})
        cells, _, tones, _ = _figures(_sum(name, mine), True, total.value)
        groups.append({"id": name or "all", "label": name, "rows": rows, "cells": {**cells, "name": [name, f"{len(rows)} held"], "qty": "", "price": ""}, "tone": tones})
    if len(groups) == 1:                # alone, it needs no heading
        groups[0]["label"] = ""
    cells, _, tones, _ = _figures(total, True, total.value)
    foot = {"cells": {**cells, "name": "Total", "qty": "", "price": "", "value": money(total.value)}, "tone": tones}
    return ledger_table(dated(_COLUMNS, session), groups, key=key, foot=foot if held else None, menu=_MENU, search="Search holdings", empty="Nothing is held here.")


def notices(held: list[Holding], may: bool = True) -> list[dict]:
    """What changes the figures of this page. The rest that wants settling is told on Overview."""
    blank = [h.name for h in held if h.source == "cost"]
    more = f" and {len(blank) - 4} more" if len(blank) > 4 else ""
    return [{"kind": "info", "title": "No market price", "body":
             f"{', '.join(escape(n) for n in blank[:4])}{more} stand{'s' if len(blank) == 1 else ''} at cost." + (f" Give {'it' if len(blank) == 1 else 'each'} its symbol, or set its price, from its menu." if may else "")}] if blank else []


def render(desk: Desk, at: Scope, quotes: Quotes, retry, price, session: date | None = None) -> None:
    """The list; or, when one is open, that share. ``session``: the day the prices are of. ``price`` draws a share's price chart."""
    held = desk.holdings(at, quotes)
    if aid := st.session_state.get("holding"):
        if any(t.asset == aid for p in desk.members(at) for t in desk.txns(p)):
            return _holding(desk, at, aid, held, price, session)
        st.session_state["holding"] = None          # not one of these portfolios' shares
    gone = sold_out(desk, at, held)
    which = shown_now(held, gone)
    _title(desk, at, held, gone if which == "Sold out" else None)
    if not desk.register(at):
        nothing_yet(desk, at)
        return
    render_notice_rail(notices(held, any(p["id"] in desk.members(at) for p in writable(desk))))
    if held and not quotes and any(h.symbol for h in held):
        retry("retry-ledger")
    chose: list[str] = []
    chosen = None
    if held or not gone:
        with card("ledger-holdings", actions=lambda: chose.append(_toolbar(desk, at, held, gone, which, session)), note=_unmatched_note(gone) if which == "Sold out" else ""):
            chosen = gone_table(desk, gone, at) if which == "Sold out" else table(desk, held, at, chose[0], f"holdings_{chose[0]}", session)
    if which == "All" or gone and not held:
        def buttons() -> None:
            if not held:
                _belongs(desk, at)
            _gone_file(desk, at, gone)
        with card("ledger-gone", "Sold out", meta=n_of(len(gone), "holding"), actions=buttons, note=_unmatched_note(gone)):
            chosen = gone_table(desk, gone, at) or chosen
    if chosen:
        _act(desk, *chosen, held)


@dataclass
class Gone:
    """A share once held here and now gone: what its sales brought, and what the shares sold had cost."""
    asset: int
    name: str
    symbol: str
    last: date
    how: str                    # how the last of it went
    cost: Decimal = ZERO
    proceeds: Decimal = ZERO
    unmatched: Decimal = ZERO   # what came for shares never bought here; no gain is made of it

    @property
    def gain(self) -> Decimal:
        return self.proceeds - self.cost


_LEAVES = SALES | {"TRANSFER_OUT", "MERGER"}


def sold_out(desk: Desk, at: Scope, held: list[Holding]) -> list[Gone]:
    """The last to go first."""
    assets, now = desk.assets(), {h.asset for h in held}
    out: dict[int, Gone] = {}
    for pid in desk.members(at):
        for t in desk.txns(pid):
            if t.asset in now or t.kind in INCOME:         # a dividend may come after the last sale
                continue
            x = out.setdefault(t.asset, Gone(t.asset, assets[t.asset]["name"], assets[t.asset]["symbol"], t.date, t.kind))
            if t.kind in _LEAVES and (x.how not in _LEAVES or t.date >= x.last):       # not a bonus or a return of capital that came after
                x.last, x.how = t.date, t.kind
        book = desk.book(pid)
        for m in book.matches:
            if m.asset in out:
                out[m.asset].cost += m.cost
                out[m.asset].proceeds += m.proceeds
        for s in book.shorts:
            if s.asset in out:
                out[s.asset].unmatched += s.proceeds
    return sorted(out.values(), key=lambda x: (-x.last.toordinal(), x.name.casefold()))


_GONE = [dict(k="name", label="Share"), dict(k="date", label="Sold on"), dict(k="cost", label="Purchases", num=True), dict(k="proceeds", label="Sales", num=True),
         dict(k="gain", label="Realised gain", num=True, keep=True)]


def gone_table(desk: Desk, gone: list[Gone], at: Scope) -> tuple[str, str] | None:
    can_write = bool({p["id"] for p in writable(desk)} & set(desk.members(at)))
    old = _old(desk, at)

    def cells(cost: Decimal, proceeds: Decimal, gain: Decimal) -> dict:
        return {"cost": money(cost), "proceeds": money(proceeds), "gain": [signed(gain), percent(rate(gain, cost))]}
    rows = []
    for x in gone:
        day, how, known = f"{x.last:%d %b %Y}", "" if x.how == "SELL" else KINDS[x.how], x.cost or x.proceeds
        got = cells(x.cost, x.proceeds, x.gain) if known else dict.fromkeys(("cost", "proceeds", "gain"), NONE)
        if x.unmatched:
            got["proceeds"] = [got["proceeds"], f"{money(x.unmatched)} left out"]
        rows.append({"id": str(x.asset), "cells": {**got, "name": [x.name, x.symbol], "date": [day, how]}, "when": f"{day} · {how}" if how else day,
                     "tone": {"gain": tone(x.gain)} if known else {}, "find": f"{x.name} {x.symbol} {day}",
                     "sort": {"date": x.last.toordinal(), "cost": float(x.cost), "proceeds": float(x.proceeds), "gain": float(x.gain)},
                     "can": ["write", *(["price"] if x.asset in old else [])] if can_write else []})
    cost, proceeds = sum((x.cost for x in gone), ZERO), sum((x.proceeds for x in gone), ZERO)
    foot = {"cells": {"name": "Total", "date": "", **cells(cost, proceeds, proceeds - cost)}, "tone": {"gain": tone(proceeds - cost)}}
    return ledger_table(_GONE, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="holdings_gone", foot=foot, menu=_MENU, search="Search what was sold")


def _unmatched_note(gone: list[Gone]) -> str:
    lost = sum((x.unmatched for x in gone), ZERO)
    return "What was sold without a matching purchase is left out of the sales and the gain: without its cost it would read as pure profit." if lost else ""


def shown_now(held: list[Holding], gone: list[Gone]) -> str:
    """Which of the lists is open. Its title is written before its buttons are drawn."""
    if not (held and gone):             # with nothing to choose between, no buttons
        return "Sold out" if gone else "Held"
    return settled("held_or_sold", LISTS)


def _colour(v: Decimal) -> str:
    return {1: "success", -1: "danger", 0: "neutral"}[tone(v)]


def _title(desk: Desk, at: Scope, held: list[Holding], gone: list[Gone] | None = None) -> None:
    if gone:
        won = sum((x.gain for x in gone), ZERO)
        known = any(x.cost or x.proceeds for x in gone)
        return title("Holdings", ("" if held else f"{escape(scope_name(desk, at))} holds nothing now. ") + f"{n_of(len(gone), 'holding')} sold out"
                     + (f", for a realised {'loss' if won < 0 else 'gain'} of ₹{money(abs(won), 0)}." if known else "."))
    value, n = sum((h.value for h in held), ZERO), len(held)
    if not n:
        return title("Holdings", f"{escape(scope_name(desk, at))} holds nothing now.")
    top = max(held, key=lambda h: h.value)
    title("Holdings", f"{n} holding{'' if n == 1 else 's'}, worth ₹{money(value, 0)}." + (
        f" The largest, {escape(top.name)}, is {float(rate(top.value, value)):.0f}% of it." if n > 1 and value else ""))


def _toolbar(desk: Desk, at: Scope, held: list[Holding], gone: list[Gone], which: str, session: date | None) -> str:
    """Which of them are listed, how they are grouped, and the file of what is listed."""
    with st.container(key="ledger-toolbar", horizontal=True, gap="small", vertical_alignment="center"):
        if held and gone:
            st.segmented_control("Show", LISTS, key="held_or_sold", label_visibility="collapsed")
        places = [desk.portfolio(p) for p in desk.members(at)]
        ways = [k for k in _GROUPED if (k != "portfolio" or len(places) > 1) and (k != "person" or len({p["entity"] for p in places}) > 1)]
        now, by = st.session_state.get("_grouped", "kind"), ""
        if held and which != "Sold out":
            by = st.selectbox("Group", ways, index=ways.index(now) if now in ways else 0, format_func=_GROUPED.get, key=f"group_{len(ways)}", label_visibility="collapsed", width=170)
            st.session_state["_grouped"] = by       # kept while other pages are open
        _belongs(desk, at)
        if which == "Sold out":
            _gone_file(desk, at, gone)
        elif held:
            st.download_button("Download", _file(desk, at, held, session), f"Holdings {today():%Y-%m-%d}.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="holdings_file", on_click=lambda: usage.event("export", "ok", "holdings as Excel"), help="What is held, as an Excel file.")
    return by


def _belongs(desk: Desk, at: Scope) -> None:
    if at[0] == "strategy" and may_choose(desk, at) and st.button("Choose what belongs to it"):       # a view of other portfolios: nothing is entered in it
        _ask(kind="set:lines", id=at[1])


def _gone_file(desk: Desk, at: Scope, gone: list[Gone]) -> None:
    from core.reports import excel
    rows = [[x.name, x.symbol, x.last, KINDS[x.how], x.cost, x.proceeds, x.gain, rate(x.gain, x.cost), x.unmatched or None] for x in gone]
    cost, proceeds = sum((x.cost for x in gone), ZERO), sum((x.proceeds for x in gone), ZERO)
    rows.append(["Total", "", None, "", cost, proceeds, proceeds - cost, rate(proceeds - cost, cost), sum((x.unmatched for x in gone), ZERO)])
    head = ["Share", "Symbol", "Sold on", "How", "Purchases", "Sales", "Realised gain", "Gain %", "Sold without a matching purchase, left out"]
    made = excel("Sold out", [f"Portfolio: {scope_name(desk, at)}", f"As on {today():%d %b %Y}"], desk.settings(), (head, rows),
                 ["@", "@", "dd mmm yyyy", "@", *["#,##0.00"] * 5])
    st.download_button("Download", made, f"Sold out {today():%Y-%m-%d}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="gone_file",
                       on_click=lambda: usage.event("export", "ok", "sold out as Excel"), help="What was sold out, as an Excel file.")


def _file(desk: Desk, at: Scope, held: list[Holding], session: date | None) -> bytes:
    from core.reports import excel
    whole = sum((h.value for h in held), ZERO)
    rows = [[h.name, h.symbol, h.qty, h.average, h.cost, h.price, {"market": "Market", "hand": "By hand", "cost": "At cost"}[h.source], h.today, h.gain, rate(h.gain, h.cost),
             h.value, rate(h.value, whole), None if h.xirr is None else h.xirr * 100] for h in held]
    rows.append(["Total", "", None, None, sum((h.cost for h in held), ZERO), None, "", sum((h.today for h in held), ZERO), sum((h.gain for h in held), ZERO),
                 rate(sum((h.gain for h in held), ZERO), sum((h.cost for h in held), ZERO)), whole, Decimal(100), None])
    head = ["Holding", "Symbol", "Quantity", "Average price", "Invested", "Price", "Price from", day_of(session), "Unrealised gain", "Gain %", "Current value", "Weight %", "XIRR %"]
    return excel("Holdings", [f"Portfolio: {scope_name(desk, at)}", f"As on {today():%d %b %Y}"], desk.settings(), (head, rows),
                 ["@" if h in ("Holding", "Symbol", "Price from") else "#,##0.######" if h == "Quantity" else "#,##0.00" for h in head])


def may_choose(desk: Desk, at: Scope) -> bool:
    return desk.can_family(scope_family(desk, at), "write")


def _ask(**what) -> None:
    st.session_state["_dialog"] = what


#: What opens a share, and at which of its views.
_TABS = {"open": "Overview", "register": "Transactions"}


def _act(desk: Desk, act: str, row: str, held: list[Holding]) -> None:
    aid = int(row)
    if aid not in desk.assets():
        return
    if act in _TABS:
        st.session_state["holding"], st.session_state["tab_share"] = aid, _TABS[act]
        st.rerun()
    if act == "actions":
        go("update", "Corporate actions", _ca_asset=aid, ca_view="")
    if act == "price":          # with a price from the market, or nothing held, only the day that tax asks about is left
        return _ask(kind=act, asset=aid, for_tax=not any(h.asset == aid and h.source != "market" for h in held))
    _ask(kind=act, asset=aid)


# ── one holding ──────────────────────────────────────────────────────────────────────────────────────────────────────
def register_table(desk: Desk, rows: list[dict], key: str, *, named: bool, placed: bool, balance: bool) -> tuple[str, str] | None:
    """Transactions, newest first. ``named``: of many shares, whose names open them. ``placed``: show which portfolio. ``balance``: shares held after each."""
    columns = [*([dict(k="share", label="Share"), dict(k="kind", label="Transaction", lead=True)] if named else [dict(k="kind", label="Transaction")]), dict(k="date", label="Date")]
    columns += [dict(k="qty", label="Quantity", num=True), dict(k="price", label="Price", num=True), dict(k="charges", label="Charges", num=True),
                dict(k="amount", label="Amount", num=True, keep=True)]
    if balance:
        columns.append(dict(k="balance", label="Balance", num=True))
    after: dict[int, Decimal] = {}
    if balance and rows:
        from core import engine
        pid, aid = rows[0]["portfolio_id"], rows[0]["asset_id"]
        done: list = []
        for t in desk.txns(pid):
            done.append(t)
            if t.asset == aid:
                after[t.id] = ZERO
        # Held at the close of each day; the last transaction of a day carries it.
        for day in {t.date for t in done if t.id in after}:
            left = engine.run(done, day, not desk.portfolio(pid)["trading"]).held(aid)[0]
            for t in done:
                if t.id in after and t.date == day:
                    after[t.id] = left
    out, families = [], {f["id"] for f in desk.families() if desk.can_family(f["id"], "write")}
    over = {p for p in {r["portfolio_id"] for r in rows} if desk.portfolio(p)["family_id"] in families}
    for r in rows:
        amount, qty, price = dec(r["amount"]), dec(r["qty"]), dec(r["price"])
        extra = dec(r["charges"]) + dec(r["brokerage"])
        if not extra and r["kind"] in ("BUY", "SELL") and price and qty:      # an import gives the total only
            extra = abs(amount - qty * price)
        about, day = [r["portfolio"]] if placed else [], f"{date.fromisoformat(r['date']):%d %b %Y}"
        about += [x for x in (dec(r["tds"]) and f"TDS ₹{money(dec(r['tds']))}", r["broker"], r["other"] and f"with {r['other']}", r["note"]) if x]
        out.append({"id": str(r["id"]), "cells": {
            "share": [r["asset"], " · ".join(about)], "kind": KINDS[r["kind"]] if named else [KINDS[r["kind"]], " · ".join(about)], "date": day,
            "qty": count(qty) if qty else (f"× {text(dec(r['ratio']))}" if r["kind"] == "SPLIT" else NONE), "price": money(price) if price else NONE,
            "charges": money(extra) if extra else NONE, "amount": money(amount) if amount else NONE,
            "balance": count(after.get(r["id"], ZERO))},
            "when": f"{day} · {KINDS[r['kind']]}" if named else day,
            "sort": {"date": date.fromisoformat(r["date"]).toordinal(), "qty": float(qty), "price": float(price), "amount": float(amount),
                     "charges": float(extra), "balance": float(after.get(r["id"], ZERO))},
            "find": f"{KINDS[r['kind']]} {r['asset']} {r['portfolio']} {r['broker'] or ''} {r['date']} {date.fromisoformat(r['date']):%d %b %Y}",
            "can": [*(["write"] if desk.can(r["portfolio_id"], "write") and not desk.portfolio(r["portfolio_id"])["locked"] else []),
                    *(["strategy"] if r["kind"] in CHOSEN and r["portfolio_id"] in over else [])], "plain": not named,
            "nomenu": not desk.can(r["portfolio_id"], "write") and r["portfolio_id"] not in over})
    return ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": out}], key=key, search="" if named else "Search transactions",
                        menu=[dict(id="edit", label="Edit", when="write"), dict(id="delete", label="Delete", when="write"),
                              dict(id="strategy", label="Add to a strategy or goal", when="strategy")],
                        empty="No transactions.")


_LOTS = [dict(k="name", label="Bought on", sub="Days held"), dict(k="qty", label="Quantity", num=True), dict(k="each", label="Price paid", num=True),
         dict(k="cost", label="Invested", num=True), dict(k="gain", label="Unrealised gain", num=True),
         dict(k="value", label="Current value", num=True, keep=True, under="gain"), dict(k="term", label="If sold now", num=True)]


def term(cls: str, bought: date, on: date) -> tuple[str, str]:
    """Whether a sale on that day is of the short or the long term, and from when it is long."""
    months = tax.long_after(cls, bought, on)
    if months is None:
        return "Short term", "however long held"
    last = tax.after(bought, months)
    return ("Long term", f"since {last + timedelta(days=1):%d %b %Y}") if on > last else ("Short term", f"long from {last + timedelta(days=1):%d %b %Y}")


def _terms(some: list[tuple[Decimal, str]]) -> list[str]:
    """How many of these would be of the long term, and how many of the short."""
    total = {k: sum((q for q, t in some if t == k), ZERO) for k in ("Long term", "Short term")}
    return [f"{count(q)} {k.lower()}" for k, q in total.items() if q]


def lots(desk: Desk, at: Scope, aid: int, price: Decimal | None) -> list[dict]:
    """What is left of each purchase, oldest first, for each portfolio that holds the share: as the rows of a table."""
    asset, df, on = desk.assets()[aid], listed(), today()
    index = dict(zip(df["SYMBOL"], df["INDEX"])).get(asset["symbol"], "") if len(df) else ""
    cls, out = tax.class_of(asset["name"], asset["isin"], index, asset["tax"]), []

    def cells(qty: Decimal, cost: Decimal) -> dict:
        value = qty * price if price is not None else cost
        return {"cells": {"qty": count(qty), "each": money(cost / qty), "cost": money(cost), "gain": [signed(value - cost), percent(rate(value - cost, cost))], "value": money(value)},
                "tone": {"gain": tone(value - cost)}}
    for pid in desk.members(at):
        own = sorted(desk.book(pid).lots.get(aid, ()), key=lambda x: (x.acquired, x.txn))
        if not own:
            continue
        rows, trading = [], desk.portfolio(pid)["trading"]
        for i, x in enumerate(own):
            row = cells(x.qty, x.cost)
            days = (on - x.acquired).days
            row["cells"] |= {"name": [f"{x.acquired:%d %b %Y}", f"{days:,} day{'' if days == 1 else 's'}{' · bonus' if x.bonus else ''}"],
                             "term": ["Business income", ""] if trading else list(term(cls, x.acquired, on))}
            value = x.qty * price if price is not None else x.cost
            rows.append({"id": f"{pid}-{i}", "plain": True, **row, "sort": {
                "name": x.acquired.toordinal(), "qty": float(x.qty), "each": float(x.cost / x.qty), "cost": float(x.cost), "gain": float(value - x.cost), "value": float(value)}})
        name = desk.portfolio(pid)["name"]
        group = cells(sum((x.qty for x in own), ZERO), sum((x.cost for x in own), ZERO))
        group["cells"] |= {"name": [name, f"{len(own)} purchase{'' if len(own) == 1 else 's'}"], "term": ["Business income", ""] if trading else _terms(
            [(x.qty, term(cls, x.acquired, on)[0]) for x in own])}
        out.append({"id": str(pid), "label": name, "rows": rows, **group})
    if len(out) == 1:
        out[0]["label"] = ""
    elif sum(len(g["rows"]) for g in out) > 12:         # who holds it, first; the purchases when asked for
        for g in out:
            g["closed"] = True
    return out


def _holding(desk: Desk, at: Scope, aid: int, held: list[Holding], price, session: date | None) -> None:
    """One share: what was paid, what it is worth, and what it did."""
    asset = desk.assets()[aid]
    h = next((x for x in held if x.asset == aid), None)
    with st.container(key="ledger-back", horizontal=True, vertical_alignment="center", gap="small"):
        if st.button("Holdings", icon=":material/arrow_back:", type="tertiary", key="to_holdings"):
            st.session_state["holding"] = None
            st.rerun()
        with st.container(key="share-facts", width="stretch"):
            st.markdown(f'<div class="facts">{" · ".join(escape(x) for x in (asset["symbol"], asset["isin"], kinds(desk)[aid]) if x)}</div>', unsafe_allow_html=True)
        if writable(desk):
            if h and h.source != "market" and st.button("Set price", type="tertiary", key="share_price", help="The market gives none for this share."):
                _ask(kind="price", asset=aid)
            if st.button("Correct", icon=":material/edit:", type="tertiary", key="share_correct", help="Its name, symbol or tax class, or join it with another."):
                _ask(kind="share", asset=aid)
    every = desk.register(at, aid)
    r = desk.returns(at, h.value if h else ZERO, asset=aid)
    whose, first = escape(scope_name(desk, at)), min(date.fromisoformat(x["date"]) for x in every)
    day, before = day_of(session), rate(h.today, h.value - h.today) if h and h.prev is not None else None
    said = ("" if not h else "No price is known, so it stands at cost. " if h.price is None else f"₹{money(h.price)} a share{', set by hand' if h.source == 'hand' else f', {percent(before)} {day[0].lower() + day[1:]}' if before is not None else ''}. ")
    earned = "stands where it began on it" if not tone(r["gain"]) else f"has {'gained' if r['gain'] > 0 else 'lost'} ₹{money(abs(r['gain']), 0)} on it"
    title(asset["name"], f"{said}{whose} {earned} since {first:%d %b %Y}{'' if h else ', and has sold it all'}.")
    render_kpi_strip([
        dict(label="Current value", value=f"₹{money(h.value, 0)}", subtext=f"{count(h.qty)} held") if h else dict(label="Current value", value=NONE, subtext="Sold out"),
        dict(label="Unrealised gain", value=rupees(h.gain) if h else NONE, subtext=f"{percent(rate(h.gain, h.cost))} on ₹{money(h.cost, 0)}" if h else "Nothing is held",
             color_class=_colour(h.gain) if h else "neutral"),
        dict(label="Realised gain", value=rupees(r["realised"]) if any(x["kind"] in SALES for x in every) else NONE, subtext="On what was sold", color_class=_colour(r["realised"])),
        dict(label="Dividends", value=f"₹{money(r['income'], 0)}" if r["income"] else NONE, subtext="Received"),
        dict(label="XIRR", value=a_year(r["xirr"] * 100) if r["xirr"] is not None else NONE, subtext="Annualised, since first purchase", color_class=_colour(r["xirr"] or 0)),
    ], key="kpi-holding")
    if tabs("share") == "Overview":
        _worth(desk, at, aid, h, every, price)
    else:
        _history(desk, at, aid, every)


def _worth(desk: Desk, at: Scope, aid: int, h: Holding | None, every: list[dict], price) -> None:
    """Its price, with what was done marked on it; then what is left of each purchase."""
    symbol, slot = desk.assets()[aid]["symbol"], st.empty()
    new = st.session_state.get("_drawn") != aid
    if symbol and new:                  # the prices can take a while to come: what the record knows stands there before them
        with slot.container(key="share-wait"):
            st.markdown('<div class="need">Reading its prices…</div>', unsafe_allow_html=True)
    if h:
        some = lots(desk, at, aid, h.price)
        n = sum(len(g["rows"]) for g in some)
        with card("ledger-lots", "Purchases still held", meta=n_of(n, "purchase"),
                  note="The oldest is sold first. A split leaves the day of purchase as it was; a bonus share counts from the day it came."):
            ledger_table(_LOTS, some, key=f"lots_{aid}_{at[0]}_{at[1]}")
    if symbol:
        done = [(date.fromisoformat(x["date"]), x["kind"] in PURCHASES, dec(x["qty"]), dec(x["price"])) for x in every if x["kind"] in PURCHASES | SALES and dec(x["qty"])]
        with slot.container(key="share-price"):
            price(symbol, float(h.average) if h else 0.0, done)
        st.session_state["_drawn"] = aid


def _history(desk: Desk, at: Scope, aid: int, every: list[dict]) -> None:
    first, second, third = st.columns([1.6, 1.2, 1.2], vertical_alignment="bottom")
    with first:
        since, until = period(desk, at, f"hold_{aid}", second, third, "This financial year" if any(
            r["date"] >= year_start(today()).isoformat() for r in every) else "All to date")
    rows = [r for r in every if since.isoformat() <= r["date"] <= until.isoformat()]
    opened, closed = (sum((desk.book(p, d).held(aid)[0] for p in desk.members(at)), ZERO) for d in (since - timedelta(days=1), until))
    one = len({r["portfolio_id"] for r in every}) == 1      # not of these days alone: one portfolio's balance stood under the opening and closing of two
    with card("ledger-txns", f"{since:%d %b %Y} to {until:%d %b %Y}", meta=f"Opening {count(opened)} · {len(rows)} transaction{'' if len(rows) == 1 else 's'} · Closing {count(closed)}"):
        chosen = register_table(desk, rows, f"txns_{aid}", named=False, placed=not one, balance=one)
    if chosen and chosen[0] in ("edit", "delete", "strategy"):
        _ask(kind=chosen[0], txn=int(chosen[1]))


#: The most lines the register draws at once.
_SEEN = 1500


def render_transactions(desk: Desk, at: Scope) -> None:
    rows = desk.register(at)
    begun = min((date.fromisoformat(r["date"]) for r in rows), default=None)
    title("Transactions", f"{n_of(len(rows), 'transaction')} for {escape(scope_name(desk, at))}, since {begun:%d %b %Y}." if begun else f"Nothing is recorded for {escape(scope_name(desk, at))} yet.")
    names = {r["asset_id"]: r["asset"] for r in rows}
    if begun is None:
        nothing_yet(desk, at)
        return
    own = own_days("reg")
    named = "visible" if own else "collapsed"
    with st.container(key="reg-controls"):
        one, left, middle, *rest = st.columns(3 + 2 * own)
    # Both boxes keep their choice while other pages are open; one that this portfolio does not have is dropped.
    offered = {"reg_share": sorted(names, key=lambda a: names[a].casefold()), "reg_kind": [k for k in KINDS if any(r["kind"] == k for r in rows)]}
    for key, options in offered.items():
        preset(key, [])
        st.session_state[key] = [x for x in st.session_state[key] if x in options]
    shares = one.multiselect("Share", offered["reg_share"], format_func=apart(offered["reg_share"], names.get), placeholder="Every share", key="reg_share", label_visibility=named)
    kinds = left.multiselect("Kind", offered["reg_kind"], format_func=KINDS.get, placeholder="Every kind", key="reg_kind", label_visibility=named)
    latest = date.fromisoformat(max(r["date"] for r in rows))
    with middle:
        since, until = period(desk, at, "reg", *(rest if own else (st, st)), "Last 1 year" if (today() - latest).days < 365 else "All to date", more=True)
    asked = [r for r in rows if (not kinds or r["kind"] in kinds) and (not shares or r["asset_id"] in shares)]
    shown = [r for r in asked if since.isoformat() <= r["date"] <= until.isoformat()]
    if asked and not shown:
        days = sorted(r["date"] for r in asked)
        _elsewhere(len(asked), *(date.fromisoformat(d) for d in (days[0], days[-1])))
        return
    may = {p["id"] for p in writable(desk)}
    seen = shown[:_SEEN]
    mine = [r for r in seen if r["portfolio_id"] in may] if at[0] != "strategy" else []
    with card("ledger-register", f"{since:%d %b %Y} to {until:%d %b %Y}", meta=f"{len(shown):,} of {len(rows):,}",
              note=f"The latest {_SEEN:,} are shown. Choose a shorter period to see earlier ones." if len(shown) > _SEEN else "",
               actions=(lambda: _on_these(desk, mine, len(mine) == len(seen))) if mine else None):
        chosen = register_table(desk, seen, "register", named=True, placed=len(desk.members(at)) > 1, balance=False)
    if chosen and chosen[0] == "open" and (aid := next((r["asset_id"] for r in seen if str(r["id"]) == chosen[1]), None)):
        go("holdings", holding=aid, tab_share="Overview")
    if chosen and chosen[0] in ("edit", "delete", "strategy"):
        _ask(kind=chosen[0], txn=int(chosen[1]))


def _elsewhere(n: int, first: date, last: date) -> None:
    """Nothing in the chosen days, but some in others: say when, and lead there."""
    def show() -> None:
        forget("reg_from", "reg_to")
        st.session_state["reg_period"] = "All to date"
    when_ = f"on {first:%d %b %Y}" if first == last else f"from {first:%d %b %Y} to {last:%d %b %Y}"
    render_empty_state("None in these days", f"There {'is 1' if n == 1 else f'are {n:,}'}, {when_}.")
    with st.container(horizontal=True, horizontal_alignment="center"):
        st.button("Show it" if n == 1 else f"Show all {n:,}", key="reg_all", on_click=show)


def _on_these(desk: Desk, rows: list[dict], every: bool) -> None:
    """What is done at once to the lines on the page: to all, or to those one may change. Never to one that is not in sight."""
    from views.frame import _shut, _slot
    n = len(rows)
    noted = [r for r in rows if r["levies"]]
    left_out = [r["id"] for r in noted if dec(r["charges"]) != desk.levied(json.loads(r["levies"]))]
    counted = [r["id"] for r in noted if dec(r["charges"])]

    def go_(**what) -> None:
        _ask(**what)
        _shut()
    with st.container(horizontal=True, horizontal_alignment="right"), _slot(), st.popover(f"Change {'this one' if n == 1 else f'these {n:,}' if every else f'{n:,} of these'}"):
        if left_out:
            st.button(f"Count the charges of {len(left_out):,} in cost", key="these_in", type="tertiary", width="stretch", on_click=go_, kwargs={"kind": "charges", "txns": left_out, "on": True})
        if counted:
            st.button(f"Take the charges of {len(counted):,} out of cost", key="these_out", type="tertiary", width="stretch", on_click=go_, kwargs={"kind": "charges", "txns": counted, "on": False})
        st.button(f"Delete {'these ' if n > 1 else 'this '}{f'{n:,}' if n > 1 else 'one'}", key="these_gone", type="tertiary", width="stretch", on_click=go_, kwargs={"kind": "many", "txns": [r["id"] for r in rows]})


# ── the forms ────────────────────────────────────────────────────────────────────────────────────────────────────────
def dialog(desk: Desk, at: Scope) -> None:
    """Open the form that was asked for. Asked once: closing it does not bring it back."""
    what = st.session_state.pop("_dialog", None)
    if not what:
        return
    st.session_state["_form"] = st.session_state.get("_form", 0) + 1
    st.session_state["_form_open"] = True
    kind, at = what["kind"], what.get("at", at)
    if kind.startswith("set:"):
        from views.tools import form
        form(desk, what)
    elif kind == "trade":
        st.session_state["note_rows"] = 1
        st.session_state.pop("_note_warn", None)
        _note_form(desk, at, what.get("asset"))
    elif kind.startswith("add:"):
        st.session_state.pop("_oth_warn", None)
        _other_form(desk, at, kind[4:], what.get("asset"), what.get("day"))
    elif kind == "password":
        from views.tools import password_form
        password_form(desk)
    elif kind == "missing":
        _missing_form(desk, what["pid"], what["asset"], what["qty"], what["by"])
    elif kind == "join":
        from views.update import join_form
        join_form(desk, what["drop"], what["keep"])
    elif kind == "undo":
        from views.update import undo_form
        undo_form(desk, what["what"], what["id"])
    elif kind == "price":
        _price_form(desk, what["asset"], what.get("for_tax", False))
    elif kind == "share":
        _share_form(desk, what["asset"])
    elif kind == "many":
        _many_form(desk, at, what["txns"])
    elif kind == "charges":
        _charges_form(desk, what["txns"], what["on"])
    elif kind == "edit":
        _edit_form(desk, at, what["txn"])
    elif kind == "strategy":
        _strategy_form(desk, at, what["txn"])
    elif kind == "delete":
        _delete_form(desk, at, what["txn"])


@st.dialog("Add to a strategy or goal")
def _strategy_form(desk: Desk, at: Scope, tid: int) -> None:
    r = next((x for x in desk.register(at) if x["id"] == tid), None)
    if r is None:
        return st.error("That transaction is no longer there.")
    if r["portfolio_id"] < 0:           # seen in a strategy, which may have only a part of it
        r = next(x for x in desk.register(("portfolio", desk.real(r["portfolio_id"]))) if x["id"] == tid)
    family = desk.portfolio(r["portfolio_id"])["family_id"]
    st.markdown(f"**{KINDS[r['kind']]}**, {count(dec(r['qty']))} {_md(r['asset'])}, {date.fromisoformat(r['date']):%d %b %Y}")
    have = {s["name"]: s["id"] for s in desk.strategies(family)}
    name = st.selectbox("Strategy or goal", list(have), index=list(have.values()).index(at[1]) if at[0] == "strategy" else None, accept_new_options=True, placeholder="Choose, or type a new name")
    qty = st.text_input("How many of these shares", placeholder=f"All {count(dec(r['qty']))}")
    st.caption("Dividends, bonuses and splits follow the shares by themselves.")
    if name in have and (now := desk.assigned(have[name]).get(tid)) is not None:
        st.caption(f"{'All' if not now else count(dec(now))} of them belong to it already.")
        if st.button("Take it out"):
            attempt(lambda: desk.unassign(have[name], [tid]), "Removed")
    if st.button("Save", type="primary", width="stretch"):
        if not name:
            return st.error("Choose a strategy or goal, or type a new name.")
        there = next((k for n, k in have.items() if n.casefold() == " ".join(name.split()).casefold()), None)
        attempt(lambda: desk.assign(there or desk.save_strategy(family, name), [tid], qty), "Added")


def _k(name: str) -> str:
    """A field's name in the form now open. Each opening has its own, or a form closed unsaved would leave its share and amounts in the next."""
    return f"{name}_{st.session_state.get('_form', 0)}"


def _place(desk: Desk, at: Scope, key: str) -> int | None:
    """Which portfolio an entry goes to: the one on screen, else asked for."""
    options = writable(desk)
    ids = [p["id"] for p in options]
    if not ids:
        st.error("There is no portfolio you may change.")
        return None
    names = {p["id"]: p["name"] if len(desk.families()) < 2 else f"{p['name']} · {p['family']}" for p in options}
    inside = [i for i in desk.members(at) if i in ids]
    return st.selectbox("Portfolio", ids, format_func=names.get, index=ids.index(inside[0]) if len(inside) == 1 else None,
                        placeholder="Choose", key=key)


def _names(desk: Desk) -> list[str]:
    return [a["name"] for a in desk.assets().values()]


def _pick(desk: Desk, label: str, key: str, asset: int | None = None, **kw) -> str | None:
    names = _names(desk)
    start = names.index(desk.assets()[asset]["name"]) if asset in desk.assets() else None
    return st.selectbox(label, names, index=start, accept_new_options=True, placeholder="Choose, or type a new name", key=key, **kw)


@st.dialog("Buy or sell", width="large")
def _note_form(desk: Desk, at: Scope, asset: int | None) -> None:
    a, b, c = st.columns([2, 1.2, 1.6])
    with a:
        pid = _place(desk, at, _k("note_pid"))
    day = b.date_input("Date", value=today(), max_value=today(), min_value=date(1950, 1, 1), key=_k("note_day"), format="DD/MM/YYYY")
    own = list(dict.fromkeys(x["broker"] for x in desk.clients(pid) if x["broker"])) if pid else []
    broker = c.selectbox("Broker", [*own, *(b for b in desk.brokers() if b not in own)], index=0 if len(own) == 1 else None, accept_new_options=True, placeholder="Optional", key=_k(f"note_broker_{pid}"))
    lines = []
    for i in range(st.session_state.get("note_rows", 1)):
        with st.container(key=f"note-line-{i}", border=True):
            top, side = st.columns([3, 1.4])
            with top:
                name = _pick(desk, "Share", _k(f"note_asset_{i}"), asset if i == 0 else None)
            kind = settled(_k(f"note_side_{i}"), ("Buy", "Sell"))       # Sell, pressed twice, was entered as a purchase
            side.segmented_control("Side", ("Buy", "Sell"), key=_k(f"note_side_{i}"))
            q, p, k = st.columns(3)
            lines.append({"side": kind.upper(), "asset": name, "qty": q.text_input("Quantity", key=_k(f"note_qty_{i}")),
                          "price": p.text_input("Price", key=_k(f"note_price_{i}")), "brokerage": k.text_input("Brokerage", key=_k(f"note_brk_{i}"))})
    if st.button("Add a line"):
        st.session_state["note_rows"] = st.session_state.get("note_rows", 1) + 1
        st.rerun(scope="fragment")
    with st.expander("Charges and contract number"):
        x, y = st.columns(2)
        contract, settlement = x.text_input("Contract note number", key=_k("note_no")), y.text_input("Settlement number", key=_k("note_set"))
        x, y, z = st.columns(3)
        levies = {"stt": x.text_input("STT", key=_k("note_stt")), "stamp": y.text_input("Stamp duty", key=_k("note_stamp")),
                  "gst": z.text_input("GST", key=_k("note_gst")), "turnover": x.text_input("Transaction charges", key=_k("note_turn")),
                  "charges": y.text_input("Other charges", key=_k("note_charges"))}
        spread = st.checkbox("Transfer the charges to the shares", value=True, key=_k("note_spread"), help="Shared among the lines by value: added to "
                             "purchases, taken from sales. It can be undone later from Transactions.")
        count_stt = st.checkbox("Count STT in the cost too", key=_k("note_stt_in"), help="Tax law does not allow it as a cost, so it is left out "
                                "unless you choose otherwise.")
    try:
        gross = [(x["side"], dec(x["qty"]) * dec(x["price"])) for x in lines]
        bought, sold = (sum((v for s, v in gross if s == side), ZERO) for side in ("BUY", "SELL"))
        st.caption(f"Purchases ₹{money(bought)} · Sales ₹{money(sold)}, before brokerage and charges")
    except EntryError as e:
        st.caption(str(e))
    entered = repr((pid, day, lines))
    about, warn = st.session_state.get("_note_warn") or ("", "")
    if about != entered:                # what was warned of has been changed since: looked at afresh
        warn = ""
    if warn:
        st.warning(_md(warn))
    if st.button("Save anyway" if warn else "Save", type="primary", width="stretch"):
        if pid is None:
            st.error("Choose a portfolio.")
            return
        if not warn:
            try:
                short = desk.short_after(pid, [(x["asset"], dec(x["qty"])) for x in lines if x["side"] == "SELL" and x["asset"]], day)
                free = [x["asset"] for x in lines if x["asset"] and dec(x["qty"]) and not dec(x["price"])]
            except EntryError as e:
                st.error(str(e))
                return
            said = [f"More of {', '.join(short)} is sold than was held on that day."] * bool(short)
            if not short and (later := desk.takes(pid, day, [(x["side"], x["asset"], x["qty"]) for x in lines if x["asset"]])):
                said.append(later)
            said += [f"{', '.join(free)} has no price."] * bool(free)
            if said:
                st.session_state["_note_warn"] = (entered, " ".join(said))
                st.rerun(scope="fragment")
        done = attempt(lambda: desk.add_note(pid, day, lines, broker=broker, contract=contract, settlement=settlement,
                                             count_stt=count_stt, spread=spread, **levies),
                       f"{n_of(len([x for x in lines if x['asset']]) or 1, 'trade')} saved", rerun=False, undo=desk)
        if done:
            _clear("note_", "_note_warn")
            st.rerun()


def _clear(*starts: str) -> None:
    for k in [k for k in st.session_state if str(k).startswith(starts)]:
        del st.session_state[k]


#: Their amount is the quantity at a price, with charges.
_PRICED = ("BUY", "SELL", "IPO", "RIGHTS", "OPENING", "REINVEST", "BUYBACK")
_BY_HAND = ["IPO", "RIGHTS", "OPENING", "BONUS", "SPLIT", "DIVIDEND", "DISTRIBUTION", "REINVEST", "BUYBACK", "DEMERGER", "MERGER", "TRANSFER_OUT",
            "INSTALMENT", "CAPITAL_RETURN", "WRITE_OFF"]


_OUTSIDE = 0            # where shares go that no portfolio here receives

#: What was saved, where the kind's own name is no noun.
_SAID = {"TRANSFER_OUT": "Transfer", "WRITE_OFF": "Write-off"}


@st.dialog("Add a transaction")
def _other_form(desk: Desk, at: Scope, kind: str, asset: int | None, on: date | None = None) -> None:
    pid = _place(desk, at, _k("oth_pid"))
    kind = st.selectbox("Kind", _BY_HAND, index=_BY_HAND.index(kind) if kind in _BY_HAND else None, format_func=KINDS.get, placeholder="Choose", key=_k("oth_kind"))
    if kind is None:
        return
    name = _pick(desk, "Share", _k("oth_asset"), asset)
    day = st.date_input("Record date" if kind in ("BONUS", "SPLIT", "DEMERGER", "MERGER") else "Date", value=on or today(), max_value=today(),
                        min_value=date(1950, 1, 1), key=_k("oth_day"), format="DD/MM/YYYY")
    given: dict = {}
    if kind in ("IPO", "RIGHTS", "OPENING", "REINVEST", "BUYBACK"):
        a, b = st.columns(2)
        given = {"qty": a.text_input("Quantity", key=_k("oth_qty")), "price": b.text_input("Price for each", key=_k("oth_price"))}
    elif kind == "BONUS":
        given = {"qty": st.text_input("Shares received", key=_k("oth_qty"))}
    elif kind == "SPLIT":
        a, b = st.columns(2)
        new, old = a.text_input("New shares", key=_k("oth_new"), placeholder="Such as 5"), b.text_input("for every old", key=_k("oth_old"), placeholder="Such as 1")
        given = {"new": new, "old": old}
    elif kind in ("DIVIDEND", "DISTRIBUTION"):
        a, b = st.columns(2, vertical_alignment="bottom")
        given = {"amount": a.text_input("Amount before tax", key=_k("oth_amt")), "tds": b.text_input("Tax deducted", key=_k("oth_tds"), placeholder="None")}
    elif kind in ("INSTALMENT", "CAPITAL_RETURN"):
        given = {"amount": st.text_input("Amount in all", key=_k("oth_amt"))}
    elif kind == "WRITE_OFF":
        given = {"qty": st.text_input("Quantity", key=_k("oth_qty"))}
    elif kind == "TRANSFER_OUT":
        given = {"qty": st.text_input("Quantity", key=_k("oth_qty"))}
        others = [p for p in writable(desk) if p["id"] != pid]
        names, families = {p["id"]: p["name"] for p in others}, {p["id"]: p["family"] for p in others}
        places = [*names, _OUTSIDE]
        given["to"] = st.selectbox("To", places, index=None, placeholder="Choose", format_func=apart(places, lambda x: names.get(x, "Someone outside Samhita, or a gift"), lambda x: families.get(x, "")), key=_k("oth_to"),
                                   help="The shares keep their first purchase dates and cost.")
    if kind in ("DEMERGER", "MERGER"):
        given["other"] = _pick(desk, "New share", _k("oth_other"))
        given["other_qty"] = st.text_input("New shares received", key=_k("oth_oqty"))
        if kind == "DEMERGER":
            given["kept"] = st.text_input("Cost left with the old share, %", key=_k("oth_kept"),
                                          help="How much of the cost stays with the old share. The company publishes it, for instance 95.32.")
    note = st.text_input("Note", key=_k("oth_note"), placeholder="Optional")
    entered = repr((pid, kind, name, day, given))
    about, warn = st.session_state.get("_oth_warn") or ("", "")
    if about != entered:                # what was warned of has been changed since: looked at afresh
        warn = ""
    if warn:
        st.warning(_md(warn))
    if st.button("Save anyway" if warn else "Save", type="primary", width="stretch"):
        if pid is None or not name:
            st.error("Choose a portfolio and a share.")
            return

        if kind == "TRANSFER_OUT" and given["to"] is None:         # the first of them was chosen unasked
            st.error("Choose where they go.")
            return
        if not warn and any(str(v or "").strip() for v in given.values()):          # left empty, it is refused below
            try:
                new, old = dec(given.get("new")), dec(given.get("old"))
                odd = desk.doubt(pid, kind, name, given.get("qty"), day)
                if not odd and (kind != "SPLIT" or new and old):
                    odd = desk.takes(pid, day, [(kind, name, given.get("qty"))], new / old if old else None)
            except EntryError as e:
                st.error(str(e))
                return
            if odd:
                st.session_state["_oth_warn"] = (entered, odd)
                st.rerun(scope="fragment")

        def work():
            if kind == "TRANSFER_OUT" and given["to"] == _OUTSIDE:
                given["to"] = None
            if kind == "SPLIT":
                new, old = dec(given.pop("new")), dec(given.pop("old"))
                given["ratio"] = new / old if old else 0
            desk.add(pid, kind, name, day, note=note, **given)
            return True
        if attempt(work, f"{_SAID.get(kind, KINDS[kind])} saved", rerun=False, undo=desk):
            _clear("oth_", "_oth_warn")
            st.rerun()


@st.dialog("Enter a purchase")
def _missing_form(desk: Desk, pid: int, name: str, qty: Decimal, by: date) -> None:
    """Shares that were sold, or are at the broker, with nothing here to say how they came. One purchase before the first sale mends every sale after it."""
    if not desk.can(pid, "write"):
        return st.error("You do not have the right to do that.")
    st.markdown(f"**{_md(name)}** in {_md(desk.portfolio(pid)['name'])}")
    kind = st.selectbox("How they came", ["BUY", "IPO", "OPENING", "RIGHTS"], key=_k("mis_kind"),
                        format_func=lambda k: {"BUY": "Bought", "OPENING": "Bought before the record begins"}.get(k, KINDS[k]))
    a, b, c = st.columns(3)
    day = a.date_input("On", value=None, max_value=by, min_value=date(1950, 1, 1), key=_k("mis_day"), format="DD/MM/YYYY")
    n, price = b.text_input("Quantity", text(qty), key=_k("mis_qty")), c.text_input("Price for each", key=_k("mis_price"))
    st.caption(f"On or before {by:%d %b %Y}. The day decides whether a gain is long or short term. A bonus or a split is added under Update, Corporate actions.")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if not day:
                raise EntryError("Enter the day they came.")
            if not dec(price):
                raise EntryError("Enter the price paid.")
            desk.add(pid, kind, name, day, qty=n, price=price)
            return True
        attempt(work, "Purchase saved", undo=desk)


@st.dialog("Set price")
def _price_form(desk: Desk, aid: int, for_tax: bool) -> None:
    """For a share the market gives no price for; or ``for_tax``, for the one day of the past that the law asks about."""
    st.markdown(f"**{_md(desk.assets()[aid]['name'])}**")
    st.caption("The market gives today's price by itself. This is its highest price on 31 January 2018, which the capital gains report needs for shares bought by then, "
               "where the exchange's own list has none." if for_tax else "The market gives no price for this share, so it stands at what was paid. The latest price set here is used in its place.")
    if for_tax:
        day, price = FAIR_DAY, st.text_input("Price on 31 January 2018")
    else:
        a, b = st.columns(2)
        day, price = a.date_input("On", value=today(), max_value=today(), min_value=date(1950, 1, 1), format="DD/MM/YYYY"), b.text_input("Price")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if not price.strip():
                raise EntryError("Enter the price.")
            desk.set_price(aid, day, price)
            return True
        attempt(work, "Price set")
    if old := desk.prices(aid):
        gone = st.selectbox("Prices set before", old, format_func=lambda x: f"{x[0]:%d %b %Y}: ₹{money(x[1])}")
        if st.button("Remove it"):
            attempt(lambda: desk.clear_price(aid, gone[0]), "Price removed")


def _md(name: str) -> str:
    # A hyphen is a mark only where a line begins (elsewhere its backslash was printed: "trades\-2024"), and an address
    # with an @ was made a link, which took the focus of the form it stood over.
    name = "".join("\\" + c if c in r"\`*_{}[]<>#+!|$~:" else c for c in name).replace("@", "\u2060@")
    return "\\" + name if name.startswith("-") else name


@st.cache_data(ttl=86400, show_spinner=False)
def listed():
    from core import listing
    df = listing.fetch()
    if df.empty:
        listed.clear()
    return df


def symbol_box(label: str, now: str, key: str) -> str | None:
    """Choose from what the NSE lists, or type a symbol it does not."""
    df = listed()
    names = dict(zip(df["SYMBOL"], df["NAME"])) if len(df) else {}
    options = list(names) if now in names or not now else [now, *names]
    return st.selectbox(label, options, index=options.index(now) if now else None, format_func=lambda s: f"{s} · {names[s]}" if s in names else s,
                        accept_new_options=True, placeholder="Search, or type a symbol", key=key)


def isin_of(symbol: str) -> str:
    df = listed()
    got = df.loc[df["SYMBOL"] == symbol, "ISIN"] if len(df) else []
    return str(got.iloc[0]) if len(got) else ""


@st.dialog("Correct name or symbol")
def _share_form(desk: Desk, aid: int) -> None:
    asset = desk.assets()[aid]
    name = st.text_input("Name", asset["name"])
    symbol = symbol_box("Symbol", asset["symbol"], f"share_sym_{aid}")
    st.caption("A BSE share is written with .BO after its code.")
    by_name = tax.CLASSES[tax.class_of(asset["name"], asset["isin"])]
    kinds = ["", *tax.CLASSES]
    cls = st.selectbox("Taxed as", kinds, index=kinds.index(asset["tax"]), format_func=lambda k: tax.CLASSES.get(k, "By its name"),
                       help=f"By its name it is taken to be: {by_name}.")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if name.strip() != asset["name"]:
                desk.rename_asset(aid, name)
            if (symbol or "") != asset["symbol"]:
                desk.set_symbols({aid: (symbol or "", isin_of((symbol or "").upper()))})
            if cls != asset["tax"]:
                desk.set_tax(aid, cls)
            return True
        attempt(work, "Saved")
    with st.expander("It is the same as another share"):
        _join_form(desk, aid)


def _join_form(desk: Desk, aid: int) -> None:
    others = {k: a["name"] for k, a in desk.assets().items() if k != aid}
    into = st.selectbox("The other one", list(others), index=None, format_func=others.get, placeholder="Choose", key=f"share_into_{aid}")
    st.caption(JOIN_NOTE)
    if st.button("Join the two"):
        if into is None:
            return st.error("Choose the other share.")
        attempt(lambda: join(desk, aid, into), "Shares joined")


JOIN_NOTE = ("The transactions of both stand under the other's name from then on. If both came from one account's files, look for trades that are "
             "now there twice.")


def join(desk: Desk, aid: int, into: int) -> None:
    desk.join_assets(aid, into)
    if st.session_state.get("holding") == aid:
        st.session_state["holding"] = into


def _one(desk: Desk, at: Scope, tid: int) -> dict | None:
    return next((r for r in desk.register(at) if r["id"] == tid), None)


@st.dialog("Edit transaction")
def _edit_form(desk: Desk, at: Scope, tid: int) -> None:
    r = _one(desk, at, tid)
    if r is None:
        st.info("That transaction is no longer there.")
        return
    st.markdown(f"**{KINDS[r['kind']]} · {_md(r['asset'])}** · {_md(r['portfolio'])}")
    if r["pair"]:
        st.info("This one moves shares between two places. Delete it and enter it again.")
        return
    day = st.date_input("Date", value=date.fromisoformat(r["date"]), max_value=today(), min_value=date(1950, 1, 1), format="DD/MM/YYYY")
    a, b, c = st.columns(3, vertical_alignment="bottom")
    qty, price = a.text_input("Quantity", r["qty"]), b.text_input("Price", r["price"])
    amount = c.text_input("Amount, with charges", r["amount"])
    ratio = st.text_input("New shares for each old one", r["ratio"]) if r["kind"] == "SPLIT" else None
    tds = st.text_input("Tax deducted", r["tds"]) if r["kind"] in ("DIVIDEND", "DISTRIBUTION") else None
    note = st.text_input("Note", r["note"])
    entered = repr((tid, day, qty, ratio))
    about, warn = st.session_state.get("_edit_warn") or ("", "")
    if about != entered:
        warn = ""
    if warn:
        st.warning(_md(warn))
    if st.button("Save anyway" if warn else "Save", type="primary", width="stretch"):
        if not warn and entered != repr((tid, date.fromisoformat(r["date"]), r["qty"], r["ratio"] if ratio is not None else None)):
            try:
                was = next(t for t in desk.txns(r["portfolio_id"]) if t.id == tid)
                about = desk.doubt(r["portfolio_id"], r["kind"], r["asset"], qty, day, tid) if day != was.date and r["kind"] != "BUYBACK" else ""
                odd = about or desk.stranded([tid], [(r["portfolio_id"], replace(was, date=day, qty=dec(qty), ratio=dec(ratio) if ratio is not None else was.ratio))])
            except EntryError as e:
                st.error(str(e))
                return
            if odd:
                st.session_state["_edit_warn"] = (entered, odd)
                st.rerun(scope="fragment")

        def work():
            now = amount
            if r["kind"] in _PRICED and not (price.strip() and amount.strip()):
                raise EntryError("Enter the price and the amount. If it cost nothing, enter 0.")
            if amount == r["amount"] and (qty, price) != (r["qty"], r["price"]) and r["kind"] in _PRICED and dec(r["price"]):
                # The amount follows the quantity and price, keeping the charges it had.
                extra = dec(r["amount"]) - dec(r["qty"]) * dec(r["price"])
                now = dec(qty) * dec(price) + extra
            desk.edit(tid, day=day, qty=qty, price=price, amount=now, note=note, ratio=ratio, tds=tds)
            return True
        attempt(work, "Transaction saved", undo=desk)


@st.dialog("Delete transaction")
def _delete_form(desk: Desk, at: Scope, tid: int) -> None:
    r = _one(desk, at, tid)
    if r is None:
        st.info("That transaction is no longer there.")
        return
    st.markdown(f"**{KINDS[r['kind']]} · {_md(r['asset'])}** · {date.fromisoformat(r['date']):%d %b %Y} · ₹{money(dec(r['amount']))}")
    if r["pair"]:
        st.caption("Its other half goes with it.")
    if odd := desk.stranded([tid]):
        st.warning(_md(odd))
    if st.button("Delete", type="primary", width="stretch"):
        attempt(lambda: desk.delete([tid]), "Transaction deleted", undo=desk)


@st.dialog("Delete these transactions")
def _many_form(desk: Desk, at: Scope, tids: list[int]) -> None:
    there = set(tids)
    rows = [r for r in desk.register(at) if r["id"] in there]
    if not rows:
        st.info("Those transactions are no longer there.")
        return
    days, places, n = [r["date"] for r in rows], sorted({r["portfolio"] for r in rows}), len(rows)
    kinds = Counter(KINDS[r["kind"]] for r in rows)
    st.markdown(f"**{n:,} transaction{'' if n == 1 else 's'}** from {date.fromisoformat(min(days)):%d %b %Y} to {date.fromisoformat(max(days)):%d %b %Y}, in {_md(', '.join(places))}: "
                f"{', '.join(f'{k} {v:,}' for k, v in kinds.most_common())}.")
    st.caption("These are the lines the page shows." + (" The other half of a transfer, merger or demerger goes with its first." if any(r["pair"] for r in rows) else ""))
    if odd := desk.stranded(tids):
        st.warning(_md(odd))
    if st.button(f"Delete {n:,}", type="primary", width="stretch"):
        attempt(lambda: desk.delete(tids), f"{n:,} transaction{'' if n == 1 else 's'} deleted", undo=desk)


@st.dialog("Charges on contract notes")
def _charges_form(desk: Desk, tids: list[int], on: bool) -> None:
    n = f"{len(tids):,} line{'' if len(tids) == 1 else 's'}"
    st.caption(f"The charges of {n} would be counted in what each share cost or brought." if on else f"The amounts of {n} would go back to what they were before charges.")
    if st.button("Count them in" if on else "Take them out", type="primary", width="stretch"):
        attempt(lambda: desk.spread_charges(tids, on), "Charges counted in cost" if on else "Charges taken out of cost", undo=desk)


__all__ = ["render", "render_transactions", "listed", "symbol_box", "isin_of", "REFUSALS", "join", "JOIN_NOTE"]
