"""The working screen: what is held, each holding's transactions, and entering or correcting them."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from html import escape

import streamlit as st

from core import tax
from core.engine import ZERO
from core.strategy import CHOSEN
from core.ledger import KINDS, Desk, EntryError, Holding, Scope, dec, text
from ui.components import panel, render_empty_state, render_kpi_strip, render_notice_rail
from ui.ledger_table import ledger_table
from views.common import (NONE, REFUSALS, a_year, apart, attempt, count, go, money, percent, period, rate, rupees, scope_family, scope_name, signed, today, tabs, title, tone, writable, year_start)

Quotes = dict[str, tuple[float, float]]

_COLUMNS = [
    dict(k="name", label="Asset"), dict(k="qty", label="Quantity", sub="Average price", num=True),
    dict(k="cost", label="Invested", num=True), dict(k="price", label="Price", num=True),
    dict(k="today", label="Today", num=True), dict(k="gain", label="Unrealised gain", num=True),
    dict(k="value", label="Current value", num=True, keep=True, under="gain"),
]
_MENU = [
    dict(id="open", label="View transactions"), dict(id="trade", label="Buy or sell", when="write"),
    dict(label="Other transactions", when="write"), dict(id="add:BONUS", label="Bonus received", when="write"),
    dict(id="add:SPLIT", label="Split", when="write"), dict(id="add:DIVIDEND", label="Dividend", when="write"), dict(id="actions", label="Corporate actions", when="write"),
    dict(id="add:DEMERGER", label="Demerger", when="write"), dict(id="add:MERGER", label="Merger", when="write"),
    dict(id="add:TRANSFER_OUT", label="Transfer to another portfolio", when="write"), dict(id="add:", label="Any other", when="write"),
    dict(label="Share", when="write"), dict(id="price", label="Set price", when="write"), dict(id="share", label="Name and symbol", when="write"),
]
_CLASSES = {"EQ": "Stocks & ETFs"}


def _figures(h: Holding, today_known: bool) -> tuple[dict, dict, dict, dict]:
    if h.asset and not h.qty:
        return {**dict.fromkeys(("cost", "price", "today", "gain", "value"), NONE), "qty": "sold out"}, {}, {}, {}
    before = h.value - h.today
    cells = {
        "qty": [count(h.qty), money(h.average)], "cost": money(h.cost),
        "price": [money(h.price), {"hand": "set by hand", "cost": "at cost"}.get(h.source, "")] if h.price is not None else [NONE, "at cost"],
        "today": [signed(h.today), percent(rate(h.today, before))] if today_known else NONE,
        "gain": [signed(h.gain), percent(rate(h.gain, h.cost))], "value": money(h.value),
    }
    sort = {"qty": float(h.qty), "cost": float(h.cost), "price": float(h.price or 0), "today": float(h.today), "gain": float(h.gain),
            "value": float(h.value)}
    tip = {"value": f"XIRR {a_year(h.xirr * 100)}"} if h.xirr is not None and h.qty else {}
    return cells, sort, {"today": tone(h.today), "gain": tone(h.gain)}, tip


def table(desk: Desk, held: list[Holding], at: Scope, key: str = "holdings") -> tuple[str, str] | None:
    names = {p: desk.portfolio(p)["name"] for p in desk.members(at)}
    can_write = any(desk.can(p, "write") for p in desk.members(at))
    groups = []
    total = Holding(0, "Net worth", "", "", ZERO, sum((h.cost for h in held), ZERO), value=sum((h.value for h in held), ZERO),
                    today=sum((h.today for h in held), ZERO))
    for cls in dict.fromkeys(h.cls for h in held):
        rows = []
        mine = [h for h in held if h.cls == cls]
        for h in mine:
            cells, sort, tones, tip = _figures(h, h.prev is not None)
            kids = []
            if len(h.parts) > 1:
                for part in h.parts:
                    k_cells, _, k_tones, _ = _figures(part, part.prev is not None)
                    kids.append({"id": f"{h.asset}-{part.portfolio}", "cells": {**k_cells, "name": names[part.portfolio]}, "tone": k_tones})
            rows.append({"id": str(h.asset), "cells": {**cells, "name": [h.name, h.symbol]}, "sort": sort, "tone": tones, "tip": tip,
                         "find": f"{h.name} {h.symbol}", "kids": kids, "can": ["write"] if can_write else []})
        part = Holding(0, "", "", cls, ZERO, sum((h.cost for h in mine), ZERO), value=sum((h.value for h in mine), ZERO),
                       today=sum((h.today for h in mine), ZERO))
        cells, _, tones, _ = _figures(part, True)
        groups.append({"id": cls, "cells": {**cells, "name": _CLASSES.get(cls, cls), "qty": "", "price": ""}, "tone": tones,
                       "label": _CLASSES.get(cls, cls), "rows": rows})
    if len(groups) == 1:                # one class needs no heading of its own
        groups[0]["label"] = ""
    cells, _, tones, _ = _figures(total, True)
    foot = {"cells": {**cells, "name": "Net worth", "qty": "", "price": ""}, "tone": tones}
    return ledger_table(_COLUMNS, groups, key=key, foot=foot if any(h.qty for h in held) else None, menu=_MENU, search="Search holdings",
                        empty="Nothing is held here.")


def notices(held: list[Holding]) -> list[dict]:
    """What changes the figures of this page. The rest that wants settling is told on Overview."""
    blank = [h.name for h in held if h.source == "cost"]
    more = f" and {len(blank) - 4} more" if len(blank) > 4 else ""
    return [{"kind": "info", "title": "No market price", "body":
             f"{', '.join(escape(n) for n in blank[:4])}{more} stand{'s' if len(blank) == 1 else ''} at cost. Give {'it' if len(blank) == 1 else 'each'} its symbol, or set its price, from its menu."}] if blank else []


def render(desk: Desk, at: Scope, quotes: Quotes, retry, price, allocation) -> None:
    """The list; or, when one is open, that share. ``price`` draws a share's price chart, ``allocation`` the measures under the parts of the whole."""
    held = desk.holdings(at, quotes)
    if aid := st.session_state.get("holding"):
        if any(t.asset == aid for p in desk.members(at) for t in desk.txns(p)):
            return _holding(desk, at, aid, held, price)
        st.session_state["holding"] = None          # not one of these portfolios' shares
    _title(desk, at, held)
    if not desk.register(at):
        render_empty_state("Nothing is recorded here yet", "Import MProfit's transaction export, or enter a contract note, from <strong>Add</strong>."
                           if writable(desk) else "Holdings appear here once whoever keeps this portfolio enters them.",
                           eyebrow=scope_name(desk, at))
        return
    if held and tabs("holdings") == "Allocation":
        return _allocation(desk, at, held, allocation)
    render_notice_rail(notices(held))
    if held and not quotes and any(h.symbol for h in held):
        retry("retry-ledger")
    gone = _sold_out(desk, at, held)
    which = _toolbar(desk, at, held, gone)
    shown = (held if which != "Sold out" else []) + (gone if which != "Held" else [])
    with panel("ledger-holdings", which if which != "All" else "Held and sold out", context=scope_name(desk, at).upper(),
               meta=" · ".join(x for x in (f"{len(held)} held" * (which != "Sold out"), f"{len(gone)} sold out" * (which != "Held")) if x)):
        chosen = table(desk, shown, at)
    if chosen:
        _act(desk, at, *chosen)


_PARTS = [dict(k="name", label="Asset"), dict(k="value", label="Current value", num=True), dict(k="part", label="Of the whole", num=True, keep=True),
          dict(k="so_far", label="With those above", num=True)]


def _allocation(desk: Desk, at: Scope, held: list[Holding], more) -> None:
    """Each share's part of the whole, largest first."""
    order = sorted(held, key=lambda h: -h.value)
    whole = sum((h.value for h in order), ZERO)
    parts = [float(rate(h.value, whole) or 0) for h in order]
    even = 10000 / sum(p * p for p in parts) if any(parts) else 0
    render_kpi_strip([
        dict(label="Largest", value=f"{parts[0]:.1f}%", subtext=order[0].name),
        dict(label="Top five", value=f"{sum(parts[:5]):.1f}%", subtext="Of the whole, together"),
        dict(label="Top ten", value=f"{sum(parts[:10]):.1f}%", subtext="Of the whole, together"),
        dict(label="As spread as", value=f"{even:.0f} equal", subtext=f"Holdings of one size; there are {len(held)}"),
    ], max_cols=4, key="kpi-allocation")
    more("map")
    rows, so_far = [], 0.0
    for h, part in zip(order, parts):
        so_far += part
        rows.append({"id": str(h.asset), "cells": {"name": [h.name, h.symbol], "value": money(h.value), "part": f"{part:.2f}%", "so_far": f"{so_far:.1f}%"},
                     "sort": {"value": float(h.value), "part": part, "so_far": so_far}, "find": f"{h.name} {h.symbol}"})
    with panel("ledger-parts", "Parts of the whole", context=scope_name(desk, at).upper(), meta="Largest first"):
        chosen = ledger_table(_PARTS, [{"id": "all", "label": "", "cells": {}, "rows": rows}], key="parts", search="Search holdings",
                              foot={"cells": {"name": "Net worth", "value": money(whole), "part": "100.00%", "so_far": ""}})
    if chosen:
        _act(desk, at, *chosen)
    if st.toggle("More measures", key="more_measures", help="How evenly it is spread, and how each holding stands against its cost"):
        more("measures")


def _sold_out(desk: Desk, at: Scope, held: list[Holding]) -> list[Holding]:
    """Shares once held here and now gone, so that their transactions can still be opened."""
    assets, now = desk.assets(), {h.asset for h in held}
    ids = {t.asset for p in desk.members(at) for t in desk.txns(p)} - now
    return sorted((Holding(a, assets[a]["name"], assets[a]["symbol"], assets[a]["cls"], ZERO, ZERO) for a in ids), key=lambda h: h.name.casefold())


def _colour(v: Decimal) -> str:
    return {1: "success", -1: "danger", 0: "neutral"}[tone(v)]


def _title(desk: Desk, at: Scope, held: list[Holding]) -> None:
    value, n = sum((h.value for h in held), ZERO), len(held)
    if not n:
        return title("Holdings", f"{escape(scope_name(desk, at))} holds nothing now.")
    top = max(held, key=lambda h: h.value)
    title("Holdings", f"{n} share{'' if n == 1 else 's'}, worth ₹{money(value, 0)}." + (
        f" The largest, {escape(top.name)}, is {float(rate(top.value, value)):.0f}% of it." if n > 1 and value else ""))


def _toolbar(desk: Desk, at: Scope, held: list[Holding], gone: list[Holding]) -> str:
    """Which of them are listed, and the file of what is held."""
    with st.container(key="ledger-toolbar", horizontal=True, gap="small", vertical_alignment="center"):
        which = st.segmented_control("Show", ("Held", "Sold out", "All"), default="Held", key="held_or_sold", label_visibility="collapsed") or "Held" if gone else "Held"
        if at[0] == "strategy" and may_choose(desk, at) and st.button("Choose what belongs to it"):       # a view of other portfolios: nothing is entered in it
            go("settings", "Strategies")
        if held:
            st.download_button("Download", _file(desk, at, held), f"Holdings {today():%Y-%m-%d}.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="holdings_file", on_click="ignore", help="What is held, as an Excel file")
    return which


def _file(desk: Desk, at: Scope, held: list[Holding]) -> bytes:
    from core.reports import excel
    whole = sum((h.value for h in held), ZERO)
    rows = [[h.name, h.symbol, h.qty, h.average, h.cost, h.price, {"market": "Market", "hand": "By hand", "cost": "At cost"}[h.source], h.today, h.gain, rate(h.gain, h.cost),
             h.value, rate(h.value, whole), None if h.xirr is None else h.xirr * 100] for h in held]
    rows.append(["Net worth", "", None, None, sum((h.cost for h in held), ZERO), None, "", sum((h.today for h in held), ZERO), sum((h.gain for h in held), ZERO),
                 rate(sum((h.gain for h in held), ZERO), sum((h.cost for h in held), ZERO)), whole, Decimal(100), None])
    head = ["Asset", "Symbol", "Quantity", "Average price", "Invested", "Price", "Price from", "Today", "Unrealised gain", "Gain %", "Current value", "Of the whole %", "XIRR %"]
    return excel("Holdings", [f"Portfolio: {scope_name(desk, at)}", f"As on {today():%d %b %Y}"], desk.settings(), (head, rows),
                 ["@" if h in ("Asset", "Symbol", "Price from") else "#,##0.######" if h == "Quantity" else "#,##0.00" for h in head])


def may_choose(desk: Desk, at: Scope) -> bool:
    return desk.can_family(scope_family(desk, at), "write")


def _ask(**what) -> None:
    st.session_state["_dialog"] = what


def _act(desk: Desk, at: Scope, act: str, row: str) -> None:
    aid = int(row)
    if aid not in desk.assets():
        return
    if act == "open":
        st.session_state["holding"], st.session_state["tab_share"] = aid, "Transactions"
        st.rerun()
    if act == "actions":
        go("update", "Corporate actions", _ca_asset=aid, ca_view="From the exchange")
    _ask(kind=act, asset=aid)


# ── one holding ──────────────────────────────────────────────────────────────────────────────────────────────────────
def register_table(desk: Desk, rows: list[dict], key: str, *, named: bool, placed: bool, balance: bool) -> tuple[str, str] | None:
    """Transactions, newest first. ``named``: show which share. ``placed``: which portfolio. ``balance``: shares held after each."""
    columns = [dict(k="kind", label="Transaction"), dict(k="date", label="Date")]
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
        about = [r["asset"]] if named else []
        about += [r["portfolio"]] if placed else []
        about += [x for x in (dec(r["tds"]) and f"TDS ₹{money(dec(r['tds']))}", r["broker"], r["other"] and f"with {r['other']}", r["note"]) if x]
        out.append({"id": str(r["id"]), "cells": {
            "kind": [KINDS[r["kind"]], " · ".join(about)], "date": f"{date.fromisoformat(r['date']):%d %b %Y}",
            "qty": count(qty) if qty else (f"× {text(dec(r['ratio']))}" if r["kind"] == "SPLIT" else NONE), "price": money(price) if price else NONE,
            "charges": money(extra) if extra else NONE, "amount": money(amount) if amount else NONE,
            "balance": count(after.get(r["id"], ZERO))},
            "when": f"{date.fromisoformat(r['date']):%d %b %Y}",
            "sort": {"date": date.fromisoformat(r["date"]).toordinal(), "qty": float(qty), "price": float(price), "amount": float(amount),
                     "charges": float(extra), "balance": float(after.get(r["id"], ZERO))},
            "find": f"{KINDS[r['kind']]} {r['asset']} {r['portfolio']} {r['broker'] or ''} {r['date']} {date.fromisoformat(r['date']):%d %b %Y}",
            "can": [*(["write"] if desk.can(r["portfolio_id"], "write") and not desk.portfolio(r["portfolio_id"])["locked"] else []),
                    *(["strategy"] if r["kind"] in CHOSEN and r["portfolio_id"] in over else [])], "plain": True,
            "nomenu": not desk.can(r["portfolio_id"], "write") and r["portfolio_id"] not in over})
    return ledger_table(columns, [{"id": "all", "label": "", "cells": {}, "rows": out}], key=key, search="Search transactions",
                        menu=[dict(id="edit", label="Edit", when="write"), dict(id="delete", label="Delete", when="write"),
                              dict(id="strategy", label="Add to a strategy or goal", when="strategy")],
                        empty="No transactions.")


def _holding(desk: Desk, at: Scope, aid: int, held: list[Holding], price) -> None:
    asset = desk.assets()[aid]
    h = next((x for x in held if x.asset == aid), None)
    with st.container(key="ledger-back"):
        if st.button("Holdings", icon=":material/arrow_back:", type="tertiary", key="to_holdings"):
            st.session_state["holding"] = None
            st.rerun()
    whose = escape(scope_name(desk, at))
    if h and h.price is not None:
        before = rate(h.today, h.value - h.today) if h.prev is not None else None
        title(asset["name"], f"₹{money(h.price)} a share{f', {percent(before)} today' if before is not None else ''}. {whose} " + (
            "stands where it began on it." if not tone(h.gain) else f"{'has gained' if h.gain > 0 else 'is down'} ₹{money(abs(h.gain), 0)} on what it holds."))
    else:
        title(asset["name"], f"{whose} holds it at cost: no price is known." if h else f"{whose} has sold it all.")
    if h:
        render_kpi_strip([
            dict(label="Held", value=count(h.qty), subtext=f"at ₹{money(h.average)} on average"),
            dict(label="Invested", value=f"₹{money(h.cost, 0)}"),
            dict(label="Unrealised gain", value=rupees(h.gain), subtext=percent(rate(h.gain, h.cost)), color_class=_colour(h.gain)),
            dict(label="Current value", value=f"₹{money(h.value, 0)}", subtext=f"Price ₹{money(h.price)}" if h.price is not None else "At cost"),
            dict(label="XIRR", value=a_year(h.xirr * 100) if h.xirr is not None else NONE, subtext="A year, with dividends",
                 color_class=_colour(Decimal(str(h.xirr or 0)))),
        ], key="kpi-holding")
    if tabs("share", None if h and h.symbol else ("Transactions",)) == "Price":
        return price(h.symbol, float(h.average))
    rows = every = desk.register(at, aid)
    first, second, third, last = st.columns([1.6, 1.2, 1.2, 1.6], vertical_alignment="bottom")
    if writable(desk) and at[0] != "strategy":
        with last:
            if st.button("Set price", key="set_price"):
                _ask(kind="price", asset=aid)
    with first:
        since, until = period(desk, at, f"hold_{aid}", second, third, "This financial year" if any(
            r["date"] >= year_start(today()).isoformat() for r in rows) else "All to date")
    rows = [r for r in every if since.isoformat() <= r["date"] <= until.isoformat()]
    opened, closed = (sum((desk.book(p, d).held(aid)[0] for p in desk.members(at)), ZERO) for d in (since - timedelta(days=1), until))
    one = len({r["portfolio_id"] for r in rows}) == 1
    with panel("ledger-txns", asset["name"], context=asset["symbol"] or "NO SYMBOL", meta=f"Opening {count(opened)} · {len(rows)} transactions · closing {count(closed)}"):
        chosen = register_table(desk, rows, f"txns_{aid}", named=False, placed=not one, balance=one)
    if chosen and chosen[0] in ("edit", "delete", "strategy"):
        _ask(kind=chosen[0], txn=int(chosen[1]))


def render_transactions(desk: Desk, at: Scope) -> None:
    rows = desk.register(at)
    begun = min((date.fromisoformat(r["date"]) for r in rows), default=None)
    title("Transactions", f"{len(rows):,} for {escape(scope_name(desk, at))}, since {begun:%d %b %Y}." if begun else f"Nothing is recorded for {escape(scope_name(desk, at))} yet.")
    left, middle, right = st.columns([2, 2, 2])
    kinds = left.multiselect("Kind", [k for k in KINDS if any(r["kind"] == k for r in rows)], format_func=KINDS.get, placeholder="Every kind")
    first = min((date.fromisoformat(r["date"]) for r in rows), default=today())
    since = middle.date_input("From", value=max(first, today() - timedelta(days=365)), min_value=date(1950, 1, 1), max_value=today(),
                              key=f"reg_from_{at}", format="DD/MM/YYYY")
    until = right.date_input("To", value=today(), min_value=date(1950, 1, 1), max_value=today(), key=f"reg_to_{at}", format="DD/MM/YYYY")
    if at[0] != "strategy" and (desk.is_admin or writable(desk)):
        with st.container(key="ledger-toolbar", horizontal=True, gap="small"):
            if st.button("Delete many"):
                _ask(kind="many")
            if any(r["levies"] for r in rows) and st.button("Transfer charges"):
                _ask(kind="charges")
    shown = [r for r in rows if since.isoformat() <= r["date"] <= until.isoformat() and (not kinds or r["kind"] in kinds)]
    with panel("ledger-register", "Transactions", context=f"{since:%d %b %Y} TO {until:%d %b %Y}".upper(), meta=f"{len(shown):,} of {len(rows):,}"):
        chosen = register_table(desk, shown[:1500], "register", named=True, placed=len(desk.members(at)) > 1, balance=False)
    if len(shown) > 1500:
        st.caption("The latest 1,500 are shown. Choose a shorter period to see earlier ones.")
    if chosen and chosen[0] in ("edit", "delete", "strategy"):
        _ask(kind=chosen[0], txn=int(chosen[1]))


# ── the forms ────────────────────────────────────────────────────────────────────────────────────────────────────────
def dialog(desk: Desk, at: Scope) -> None:
    """Open the form that was asked for. Asked once: closing it does not bring it back."""
    what = st.session_state.pop("_dialog", None)
    if not what:
        return
    kind = what["kind"]
    if kind == "trade":
        st.session_state["note_rows"] = 1
        st.session_state.pop("_note_warn", None)
        _note_form(desk, at, what.get("asset"))
    elif kind.startswith("add:"):
        _other_form(desk, at, kind[4:], what.get("asset"))
    elif kind == "password":
        from views.tools import password_form
        password_form(desk)
    elif kind == "missing":
        _missing_form(desk, at)
    elif kind == "price":
        _price_form(desk, what["asset"])
    elif kind == "many":
        _many_form(desk, at)
    elif kind == "charges":
        _charges_form(desk, at)
    elif kind == "share":
        _share_form(desk, what["asset"])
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
            attempt(lambda: desk.unassign(have[name], [tid]), "Taken out")
    if st.button("Save", type="primary", width="stretch", disabled=not name):
        there = next((k for n, k in have.items() if n.casefold() == " ".join(name.split()).casefold()), None)
        attempt(lambda: desk.assign(there or desk.save_strategy(family, name), [tid], qty), "Added")


def _place(desk: Desk, at: Scope, key: str) -> int | None:
    """Which portfolio an entry goes to: the one on screen, else asked for."""
    options = writable(desk)
    ids = [p["id"] for p in options]
    if not ids:
        st.error("There is no portfolio you may write in.")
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


@st.dialog("Contract note", width="large")
def _note_form(desk: Desk, at: Scope, asset: int | None) -> None:
    a, b, c = st.columns([2, 1.2, 1.6])
    with a:
        pid = _place(desk, at, "note_pid")
    day = b.date_input("Date", value=today(), max_value=today(), min_value=date(1950, 1, 1), key="note_day", format="DD/MM/YYYY")
    broker = c.selectbox("Broker", desk.brokers(), index=None, accept_new_options=True, placeholder="Optional", key="note_broker")
    lines = []
    for i in range(st.session_state.get("note_rows", 1)):
        with st.container(key=f"note-line-{i}", border=True):
            top, side = st.columns([3, 1.4])
            with top:
                name = _pick(desk, "Share", f"note_asset_{i}", asset if i == 0 else None)
            kind = side.segmented_control("Side", ["Buy", "Sell"], default="Buy", key=f"note_side_{i}") or "Buy"
            q, p, k = st.columns(3)
            lines.append({"side": kind.upper(), "asset": name, "qty": q.text_input("Quantity", key=f"note_qty_{i}"),
                          "price": p.text_input("Price", key=f"note_price_{i}"), "brokerage": k.text_input("Brokerage", key=f"note_brk_{i}")})
    if st.button("Add a line"):
        st.session_state["note_rows"] = st.session_state.get("note_rows", 1) + 1
        st.rerun(scope="fragment")
    with st.expander("Charges and contract number"):
        x, y = st.columns(2)
        contract, settlement = x.text_input("Contract note number", key="note_no"), y.text_input("Settlement number", key="note_set")
        x, y, z = st.columns(3)
        levies = {"stt": x.text_input("STT", key="note_stt"), "stamp": y.text_input("Stamp duty", key="note_stamp"),
                  "gst": z.text_input("GST", key="note_gst"), "turnover": x.text_input("Transaction charges", key="note_turn"),
                  "charges": y.text_input("Other charges", key="note_charges")}
        spread = st.checkbox("Transfer the charges to the shares", value=True, key="note_spread", help="Shared among the lines by value: added to "
                             "purchases, taken from sales. It can be undone later from All transactions.")
        count_stt = st.checkbox("Count STT in the cost too", key="note_stt_in", help="Tax law does not allow it as a cost, so it is left out "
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
        st.warning(warn)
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
            said += [f"{', '.join(free)} has no price."] * bool(free)
            if said:
                st.session_state["_note_warn"] = (entered, " ".join(said))
                st.rerun(scope="fragment")
        done = attempt(lambda: desk.add_note(pid, day, lines, broker=broker, contract=contract, settlement=settlement,
                                             count_stt=count_stt, spread=spread, **levies),
                       "Contract note saved", rerun=False)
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


@st.dialog("Other transaction")
def _other_form(desk: Desk, at: Scope, kind: str, asset: int | None) -> None:
    pid = _place(desk, at, "oth_pid")
    kind = st.selectbox("Kind", _BY_HAND, index=_BY_HAND.index(kind) if kind in _BY_HAND else 0, format_func=KINDS.get, key="oth_kind")
    name = _pick(desk, "Share", "oth_asset", asset)
    day = st.date_input("Record date" if kind in ("BONUS", "SPLIT", "DEMERGER", "MERGER") else "Date", value=today(), max_value=today(),
                        min_value=date(1950, 1, 1), key="oth_day", format="DD/MM/YYYY")
    given: dict = {}
    if kind in ("IPO", "RIGHTS", "OPENING", "REINVEST", "BUYBACK"):
        a, b = st.columns(2)
        given = {"qty": a.text_input("Quantity", key="oth_qty"), "price": b.text_input("Price for each", key="oth_price")}
    elif kind == "BONUS":
        given = {"qty": st.text_input("Shares received", key="oth_qty")}
    elif kind == "SPLIT":
        a, b = st.columns(2)
        new, old = a.text_input("New shares", "5", key="oth_new"), b.text_input("for every old", "1", key="oth_old")
        given = {"new": new, "old": old}
    elif kind in ("DIVIDEND", "DISTRIBUTION"):
        a, b = st.columns(2)
        given = {"amount": a.text_input("Amount in all, before tax", key="oth_amt"), "tds": b.text_input("Tax deducted", key="oth_tds", placeholder="None")}
    elif kind in ("INSTALMENT", "CAPITAL_RETURN"):
        given = {"amount": st.text_input("Amount in all", key="oth_amt")}
    elif kind == "WRITE_OFF":
        given = {"qty": st.text_input("Quantity", key="oth_qty")}
    elif kind == "TRANSFER_OUT":
        given = {"qty": st.text_input("Quantity", key="oth_qty")}
        others = [p for p in writable(desk) if p["id"] != pid]
        names, families = {p["id"]: p["name"] for p in others}, {p["id"]: p["family"] for p in others}
        given["to"] = st.selectbox("To", [*names, None], format_func=apart([*names, None], lambda x: names.get(x, "Someone outside Samhita, or a gift"), lambda x: families.get(x, "")), key="oth_to",
                                   help="The shares keep their first purchase dates and cost.")
    if kind in ("DEMERGER", "MERGER"):
        given["other"] = _pick(desk, "New share", "oth_other")
        given["other_qty"] = st.text_input("New shares received", key="oth_oqty")
        if kind == "DEMERGER":
            given["kept"] = st.text_input("Percentage of the cost that stays with the old share", key="oth_kept",
                                          help="The company publishes it, for instance 95.32.")
    note = st.text_input("Note", key="oth_note", placeholder="Optional")
    if st.button("Save", type="primary", width="stretch"):
        if pid is None or not name:
            st.error("Choose a portfolio and a share.")
            return

        def work():
            if kind == "SPLIT":
                new, old = dec(given.pop("new")), dec(given.pop("old"))
                given["ratio"] = new / old if old else 0
            desk.add(pid, kind, name, day, note=note, **given)
            return True
        if attempt(work, f"{KINDS[kind]} saved", rerun=False):
            _clear("oth_")
            st.rerun()


@st.dialog("Sales with no purchase")
def _missing_form(desk: Desk, at: Scope) -> None:
    rows = [m for m in desk.unmatched(at) if desk.can(m["portfolio_id"], "write")]
    if not rows:
        st.write("Every sale has its purchase.")
        return
    i = st.selectbox("Sale", range(len(rows)), format_func=apart(range(len(rows)), lambda n: f"{rows[n]['asset']}: {count(rows[n]['qty'])} sold {rows[n]['date']:%d %b %Y}",
                                                                      lambda n: rows[n]["portfolio"]))
    m = rows[i]
    st.caption(f"{m['portfolio']} · sold for ₹{money(m['proceeds'])}")
    kind = st.selectbox("How they came", ["IPO", "OPENING", "RIGHTS"], format_func=lambda k: {"OPENING": "Bought before the record begins"}.get(k, KINDS[k]))
    a, b = st.columns(2)
    day = a.date_input("On", value=m["date"] - timedelta(days=7), max_value=m["date"], min_value=date(1950, 1, 1), key=f"mis_day_{i}", format="DD/MM/YYYY")
    price = b.text_input("Price for each", key=f"mis_price_{i}")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if not dec(price):
                raise EntryError("Enter the price paid.")
            desk.add(m["portfolio_id"], kind, m["asset"], day, qty=m["qty"], price=price)
            return True
        attempt(work, "Purchase saved")


@st.dialog("Set price")
def _price_form(desk: Desk, aid: int) -> None:
    asset = desk.assets()[aid]
    st.markdown(f"**{_md(asset['name'])}**")
    if asset["symbol"]:
        st.caption(f"The market's price for {asset['symbol']} is used when there is one. A price set here stands in when there is not.")
    a, b = st.columns(2)
    day, price = a.date_input("On", value=today(), max_value=today(), min_value=date(1950, 1, 1), format="DD/MM/YYYY"), b.text_input("Price")
    if st.button("Save", type="primary", width="stretch"):
        def work():
            if not price.strip():
                raise EntryError("Enter the price.")
            desk.set_price(aid, day, price)
            return True
        attempt(work, "Price set")
    old = desk.prices(aid)
    if old:
        gone = st.selectbox("Prices set before", old, format_func=lambda x: f"{x[0]:%d %b %Y}: ₹{money(x[1])}")
        if st.button("Remove it"):
            attempt(lambda: desk.clear_price(aid, gone[0]), "Price removed")


def _md(name: str) -> str:
    return "".join("\\" + c if c in r"\`*_{}[]<>#+-!|$~:" else c for c in name)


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
                        accept_new_options=True, placeholder="Search the exchange's list, or type a symbol", key=key)


def isin_of(symbol: str) -> str:
    df = listed()
    got = df.loc[df["SYMBOL"] == symbol, "ISIN"] if len(df) else []
    return str(got.iloc[0]) if len(got) else ""


@st.dialog("Name and symbol")
def _share_form(desk: Desk, aid: int) -> None:
    asset = desk.assets()[aid]
    name = st.text_input("Name", asset["name"])
    symbol = symbol_box("Symbol", asset["symbol"], f"share_sym_{aid}")
    st.caption("A BSE share is written with .BO after its code.")
    by_name = tax.CLASSES[tax.class_of(asset["name"], asset["isin"])]
    kinds = ["", *tax.CLASSES]
    cls = st.selectbox("Taxed as", kinds, index=kinds.index(asset["tax"]), format_func=lambda k: tax.CLASSES.get(k, f"By its name: {by_name.lower()}"))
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
        others = {k: a["name"] for k, a in desk.assets().items() if k != aid}
        into = st.selectbox("The other one", list(others), index=None, format_func=others.get, placeholder="Choose", key=f"share_into_{aid}")
        st.caption(JOIN_NOTE)
        if st.button("Join the two", disabled=into is None):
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
        st.write("That transaction is no longer there.")
        return
    st.markdown(f"**{KINDS[r['kind']]} · {_md(r['asset'])}** · {_md(r['portfolio'])}")
    if r["pair"]:
        st.info("This one moves shares between two places. Delete it and enter it again.")
        return
    day = st.date_input("Date", value=date.fromisoformat(r["date"]), max_value=today(), min_value=date(1950, 1, 1), format="DD/MM/YYYY")
    a, b, c = st.columns(3)
    qty, price = a.text_input("Quantity", r["qty"]), b.text_input("Price", r["price"])
    amount = c.text_input("Amount, with charges", r["amount"])
    ratio = st.text_input("New shares for each old one", r["ratio"]) if r["kind"] == "SPLIT" else None
    tds = st.text_input("Tax deducted", r["tds"]) if r["kind"] in ("DIVIDEND", "DISTRIBUTION") else None
    note = st.text_input("Note", r["note"])
    if st.button("Save", type="primary", width="stretch"):
        def work():
            now = amount
            if amount == r["amount"] and (qty, price) != (r["qty"], r["price"]) and r["kind"] in _PRICED and dec(r["price"]):
                # The amount follows the quantity and price, keeping the charges it had.
                extra = dec(r["amount"]) - dec(r["qty"]) * dec(r["price"])
                now = dec(qty) * dec(price) + extra
            desk.edit(tid, day=day, qty=qty, price=price, amount=now, note=note, ratio=ratio, tds=tds)
            return True
        attempt(work, "Transaction saved")


@st.dialog("Delete transaction")
def _delete_form(desk: Desk, at: Scope, tid: int) -> None:
    r = _one(desk, at, tid)
    if r is None:
        st.write("That transaction is no longer there.")
        return
    st.markdown(f"**{KINDS[r['kind']]} · {_md(r['asset'])}** · {date.fromisoformat(r['date']):%d %b %Y} · ₹{money(dec(r['amount']))}")
    if r["pair"]:
        st.write("Its other half goes with it.")
    if st.button("Delete", type="primary", width="stretch"):
        attempt(lambda: desk.delete([tid]), "Transaction deleted")


@st.dialog("Delete many transactions")
def _many_form(desk: Desk, at: Scope) -> None:
    pid = _place(desk, at, "many_pid")
    a, b = st.columns(2)
    since = a.date_input("From", value=year_start(today()), min_value=date(1950, 1, 1), max_value=today(), key="many_from", format="DD/MM/YYYY")
    until = b.date_input("To", value=today(), min_value=date(1950, 1, 1), max_value=today(), key="many_to", format="DD/MM/YYYY")
    if pid is None:
        return
    rows = [r for r in desk.register(("portfolio", pid)) if since.isoformat() <= r["date"] <= until.isoformat()]
    kinds = st.multiselect("Kind", [k for k in KINDS if any(r["kind"] == k for r in rows)], format_func=KINDS.get, placeholder="Every kind", key="many_kind")
    rows = [r for r in rows if not kinds or r["kind"] in kinds]
    st.markdown(f"**{len(rows):,} transactions** from {since:%d %b %Y} to {until:%d %b %Y} would go.")
    sure = st.checkbox("Delete them all", key="many_sure")
    if st.button("Delete", type="primary", width="stretch", disabled=not (rows and sure)):
        if attempt(lambda: desk.delete([r["id"] for r in rows]), "Transactions deleted", rerun=False):
            _clear("many_")
            st.rerun()


@st.dialog("Transfer charges")
def _charges_form(desk: Desk, at: Scope) -> None:
    st.caption("The charges on contract notes, counted in what each share cost or brought. Taking them out again restores the amounts as they were.")
    pid = _place(desk, at, "lev_pid")
    a, b = st.columns(2)
    since = a.date_input("From", value=year_start(today()), min_value=date(1950, 1, 1), max_value=today(), key="lev_from", format="DD/MM/YYYY")
    until = b.date_input("To", value=today(), min_value=date(1950, 1, 1), max_value=today(), key="lev_to", format="DD/MM/YYYY")
    on = st.segmented_control("Charges", ["Count them in cost", "Take them out"], default="Count them in cost", key="lev_on") != "Take them out"
    if st.button("Save", type="primary", width="stretch", disabled=pid is None):
        attempt(lambda: f"{desk.spread_charges(pid, since, until, on)}", "Charges transferred" if on else "Charges taken out")


__all__ = ["render", "render_transactions", "listed", "symbol_box", "isin_of", "REFUSALS", "join", "JOIN_NOTE"]
