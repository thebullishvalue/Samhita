"""Bringing files in: read, show what would happen, then do it. Nothing is saved before it has been shown."""

from __future__ import annotations

from html import escape
from dataclasses import replace
from datetime import date

import streamlit as st

from core import importers, listing
from core.importers import broker, mprofit
from core.marks import clean
from core.ledger import KINDS, Aside, Desk, EntryError, NothingNew, Plan, Row, firm
from ui.components import render_empty_state, render_notice_rail
from ui.ledger_table import ledger_table
from ui import usage
from views.common import REFUSALS, attempt, card, count, door, money, n_of, plain_table, scope, scope_family, settled, slug, today, when, writable
from views.portfolio import _md, isin_of, listed, symbol_box


def render(desk: Desk) -> None:
    places = writable(desk, "import")
    if not places and not desk.is_admin:
        render_empty_state("Importing is not open to you", "Whoever manages Samhita can allow it, for each family.", eyebrow="Import")
        return
    _after(desk)
    _files(desk, places)
    _log(desk)


def _files(desk: Desk, places: list[dict]) -> None:
    with card("import-files", "Import trades") as it, st.container(key="import-body-files"):
        files = st.file_uploader("Files", type=["csv", "xlsx", "xls", "txt", "html"], accept_multiple_files=True, key=f"up_{st.session_state.get('_up', 0)}", label_visibility="collapsed")
        if not files:
            it.note = ("From MProfit: open a portfolio, View all transactions, All to date, Export. Or a broker's trade book: the client code in it finds the portfolio, and a broker not met before is asked about once. "
                       "Or a list of holdings, with ASSET NAME, QUANTITY and AVERAGE PRICE. Several at once if you like. What is here already is not added again.")
    if not files:
        return
    homes = [_home(desk, f) for f in files]             # a file whose client code is registered goes to that portfolio, whichever family it is in
    family, fid = "", None
    if None in homes:
        at = scope(desk)
        families = {f["id"]: f["name"] for f in desk.families()}
        now = families.get(scope_family(desk, at)) if at else None
        now = next((families.get(desk.portfolio(p)["family_id"]) for p in homes if p), now)
        options = list(families.values())
        family = st.selectbox("Family", options, index=options.index(now) if now else None, accept_new_options=desk.is_admin,
                              placeholder="Choose, or type a new name" if desk.is_admin else "Choose", key="imp_family",
                              help="For the files whose client code is not registered yet." if any(homes) else None)
        fid = next((k for k, v in families.items() if family and v.casefold() == family.strip().casefold()), None)
    ready, waiting, blocked = [], 0, False
    for f, home in zip(files, homes):
        got = _one_file(desk, places, fid, f, home)
        waiting += got is None
        ready += [got] if got else []
    sent: dict[str, str] = {}
    said: list[tuple[str, str, str]] = []
    for r in ready:
        if r["held"] and sent.setdefault(r["held"], r["portfolio"]).casefold() != r["portfolio"].casefold():
            said.append(("warning", "One account, two portfolios", f"{r['held']} is one account, and two of these files would put it in {sent[r['held']]} and in {r['portfolio']}. Choose one portfolio for both."))
            blocked = True
    named = [(r["portfolio"].casefold(), r.get("held", "")) for r in ready]           # two accounts of one portfolio are as they should be
    if len(set(named)) < len(named):
        said.append(("info", "Two files, one portfolio", "That is right only if they are parts of one account's record."))
    todo = [r for r in ready if r["new"]]
    total = sum(r["new"] for r in todo)
    if waiting and todo:
        said.append(("info", "Files that wait", f"{'One other file is' if waiting == 1 else f'{waiting} other files are'} not part of this: what {'it needs' if waiting == 1 else 'they need'} is said above. {'It stays' if waiting == 1 else 'They stay'} here after this import."))
    render_notice_rail([dict(kind=k, title=t, body=escape(b)) for k, t, b in said])
    if not todo:
        return
    if st.button(f"Import {total:,} transaction{'' if total == 1 else 's'}", type="primary", disabled=blocked or any(not r["pid"] for r in todo) and not family):
        attempt(lambda: _do(desk, family, fid, todo), rerun=False)
        if st.session_state.get("_imported"):
            st.session_state["_said"] = st.session_state.pop("_imported")
            if not waiting:                 # those that wait would have to be added again
                st.session_state["_up"] = st.session_state.get("_up", 0) + 1
            st.rerun()


def _do(desk: Desk, family: str, fid: int | None, todo: list[dict]) -> None:
    done, added, left, went = 0, 0, 0, {}
    try:
        for name, what in (*([(family, "family")] if any(not r["pid"] for r in todo) else []), *((r["portfolio"], "portfolio") for r in todo)):      # a name refused later would leave an empty family behind
            clean(name, what)
        if fid is None:
            fid = desk.add_family(family) if any(not r["pid"] for r in todo) else desk.portfolio(todo[0]["pid"])["family_id"]
        for r in todo:
            pid = r["pid"] or next((p["id"] for p in desk.portfolios(fid) if p["name"].casefold() == r["portfolio"].casefold()), None)
            if pid is None:
                pid = desk.save_portfolio(fid, r["portfolio"])
            n = 0
            try:                        # two files brought in together may hold the same trades: the second adds what the first did not
                iid = desk.import_rows(pid, r["rows"], r["file"], r["kind"], r["aside"], r["alike"], r["differs"],
                                       r.get("broker", ""), r.get("account", ""), r.get("names"))
                n = next(x["added"] for x in desk.imports() if x["id"] == iid)
            except NothingNew:
                pass
            done, added, left, went[pid] = done + 1, added + n, left + max(0, r["new"] - n), went.get(pid, 0) + n
    finally:                            # what went in stays in, and is said, whatever stopped the rest
        if done:
            here, now = [desk.portfolio(p)["family_id"] for p in went], scope(desk)         # each file may have gone to a family of its own
            fid = scope_family(desk, now) if now and scope_family(desk, now) in here else here[0]
            st.session_state["scope"] = ("family", fid)
            st.session_state["_imported"] = f"{done} of {len(todo)} files imported" if done < len(todo) else "Imported"
            st.session_state["_after"] = (fid, added, left, went)
            match_symbols(desk, {r.asset.casefold() for f in todo for r in f["rows"]})


def _after(desk: Desk) -> None:
    """What the last import did, and where to go from it."""
    fid, added, left, went = st.session_state.get("_after") or (None, 0, 0, {})
    if fid not in {f["id"] for f in desk.families()}:
        return
    names = {p["id"]: p["name"] for p in desk.portfolios()}
    went = {p: n for p, n in went.items() if p in names}
    render_notice_rail([{"kind": "success", "title": "Imported", "body": f"{added:,} transaction{'' if added == 1 else 's'} came in{': ' + ', '.join(f'{names[p]} {n:,}' for p, n in went.items()) if len(went) > 1 else ''}." + (
        f" {left:,} left out, because another of these files had already brought the same share and day. Add that file again to see them." if left else "")}])
    if any(p["family_id"] == fid for p in writable(desk)):
        door(desk, "Corporate actions", "See the corporate actions")


def _upto(desk: Desk) -> str:
    """How far each portfolio's trades go, so that the one left behind is seen."""
    some = [(p["name"], max(d)) for p in writable(desk, "import") if (d := [t.date for t in desk.txns(p["id"]) if t.kind in ("BUY", "SELL")])]
    return "The last trade in each portfolio: " + " · ".join(f"{escape(n)} {d:%d %b %Y}" for n, d in sorted(some, key=lambda x: x[1])) + "." if len(some) > 1 else ""


def _record_file(desk: Desk, name: str, data: bytes, n: str) -> tuple | None:
    """MProfit's export, or a list of holdings; None while its date must be chosen."""
    def settled(on: date | None = None) -> tuple:
        kind, rows, aside = importers.read(name, data, on)
        have = {a["name"].casefold() for a in desk.assets().values()}
        new = [r for r in rows if r.asset.casefold() not in have and not r.symbol and not r.isin]
        ours = kind == "Opening balances"           # its names may be symbols; MProfit's are names already
        told = {} if ours else _told_by_price(new)
        rows = [replace(r, symbol=told[r.asset][0], isin=told[r.asset][1]) if r.asset in told else r for r in rows]
        certain = listing.match(list({r.asset for r in new}), listed())
        unsure = sorted({r.asset for r in new if r.asset not in certain and r.asset not in told}) if have and not ours else []
        rows = desk.settle(rows, listed(), ours)
        meant = _taken(desk, rows, [p["id"] for p in writable(desk, "import")], n)
        rows = [replace(r, asset=meant[r.asset]["name"]) if r.asset in meant else r for r in rows]
        return kind, rows, aside, {}, {"unsure": [x for x in unsure if x not in meant]}
    try:
        return settled()
    except REFUSALS as e:
        if "no dates" not in str(e):
            raise
    on = st.date_input("These were held on", value=None, max_value=today(), min_value=date(1950, 1, 1), key=f"imp_on_{n}",
                       help="The sheet has no dates. Gains and tax will count from this day.", format="DD/MM/YYYY")
    return settled(on) if on else None


_UNKNOWN = "Its share is not chosen yet"
_KEPT = dict(show_spinner="Reading the file", max_entries=12, ttl=3600)


@st.cache_data(**_KEPT)
def _is_trades(name: str, data: bytes) -> bool:
    return bool(importers.trades(name, data))


@st.cache_data(**_KEPT)
def _opened(name: str, data: bytes, saved: tuple, codes: tuple) -> tuple[broker.Reading, broker.Trades | None, list[str], list[list[str]], list[int], str]:
    """(how the file is read, its trades, its heading, a few lines, the columns with a minus, and why it could not be read)."""
    sheets = importers.trades(name, data)
    s, t, why = sheets[0], None, ""
    how = broker.recognise(s, name, {sign: (kind, dict(cols), by) for sign, kind, cols, by in saved}, dict(codes))
    if how.state != "unknown":
        try:
            t = broker.read(sheets, None if how.state == "known" else how.columns, how.kind, how.broker,
                            how.state == "known" or how.state == "yours" and how.kind not in broker.TEMPLATES)
            tried, off = t.summed
            if how.state == "changed" and off * 5 > tried:
                t, why = None, f"Quantity × price is not the amount in {off:,} of its {tried:,} lines."
        except REFUSALS as e:
            why = str(e)
        if t is None and how.state != "yours":
            how.state = "unknown"
    return (how, t, s.head, [["" if c is None or c != c else str(c) for c in cells] for _, cells in s.lines[:4]], [i for i in range(len(s.head)) if broker.has_minus(s, i)], why)


def _open(desk: Desk, name: str, data: bytes) -> tuple:
    codes = {c["code"]: c["broker"] for c in desk.clients() if c["broker"] and (len(c["code"]) > 5 or c["code"] and not c["code"].isdigit())}
    return _opened(name, data, tuple((sign, kind, tuple(cols.items()), by) for sign, (kind, cols, by) in desk.templates().items()), tuple(sorted(codes.items())))


def client_of(desk: Desk, file: str, said: str, words: frozenset[str], kind: str = "", by: str = "") -> str:
    """The client's code in a broker's file: beside its label, or, of those registered, one that stands anywhere above the heading, or in the file's own name."""
    ours = [c["code"] for c in desk.clients() if c["code"] and (not by or not c["broker"] or firm(c["broker"]) == firm(by))]
    if said:                            # a label is the file's own word: another code above the heading may be a branch's, or whoever took the file out
        return said.upper()
    met = [c for c in ours if c in words and (len(c) > 5 or not c.isdigit())]             # 2025 is a year sooner than a client
    return met[0] if len(met) == 1 else broker.code_in_name(file, kind, ours)


def _code(desk: Desk, name: str, t: broker.Trades) -> str:
    return "" if len(t.clients) > 1 else client_of(desk, name, t.account, t.words, t.kind, t.broker)


def _home(desk: Desk, f) -> int | None:
    """The portfolio whose account this file is of."""
    if not _is_trades(f.name, f.getvalue()):
        return None
    t = _open(desk, f.name, f.getvalue())[1]
    return desk.account(t.broker, _code(desk, f.name, t)) if t else None


def _columns(columns: dict[str, int], head: list[str]) -> str:
    return " · ".join(f"{broker.LABELS[f]}: {head[i].upper()}" for f, i in columns.items() if i < len(head) and f in broker.LABELS)


def _broker_file(desk: Desk, name: str, data: bytes, n: str, home: int | None = None) -> tuple | None:
    """(kind, rows, lines left aside, what to remember, what to say) of a broker's trades; None while something must be chosen."""
    how, t, head, few, minus, why = _open(desk, name, data)
    sign = "|".join(head)
    if how.state == "unknown" and broker.is_money(head):
        raise EntryError("This is a ledger of money: what was paid and received, with no shares or quantities in it. Ask your broker's site for the trade book "
                         "instead, also called trade history or contract-wise trades.")
    if how.state == "unknown" or st.session_state.get(f"col_own_{n}") == sign:
        _match_columns(desk, sign, head, few, how, minus, n, why)
        return None
    if how.state == "changed":
        lost = "Brokerage is no longer told apart from the price in it, so it stands as 0; what was paid is right. " if {"net"} <= set(how.columns) and "price" not in how.columns else ""
        render_notice_rail([{"kind": "warning", "title": f"{how.broker or how.kind} has changed this file", "body": " ".join(filter(None, (
            f"{', '.join(f'{a.upper()} is now {b.upper()}' for a, b in how.renamed)}." if how.renamed else "", f"No longer in it: {_some([h.upper() for h in how.gone])}." if how.gone else "",
            f"New in it: {_some([h.upper() for h in how.came])}." if how.came else "", lost.strip(), "It was read all the same. Look at a few lines before importing.")))}])
        if st.button("Match its columns yourself", key=f"col_mine_{n}"):
            st.session_state[f"col_own_{n}"] = sign
            st.rerun()
    if how.state == "yours":
        with st.container(key=f"import-kept-{n}", horizontal=True, vertical_alignment="center"):
            st.caption(f"Read with your template “{how.kind}”. {_columns(how.columns, head)}")
            if st.button("Match its columns again", key=f"col_again_{n}"):
                attempt(lambda: desk.forget_template(sign) or True)
    if t is None:
        st.error(why or "No trades could be read from this file.")
        return None
    if listed().empty and set(r.asset for r in t.rows) - set(desk.know(t.kind, t.rows, listed())):
        st.error("The exchange's list of shares could not be read just now, and this file has shares it is needed for. Try again in a minute.")
        return None
    if len(t.clients) > 1:
        raise EntryError(f"This file has the trades of {len(t.clients)} clients: {_some(list(t.clients))}. Bring in one file for each.")
    known, taken = _shares(desk, t, n, [home] if home else [p["id"] for p in writable(desk, "import")], _code(desk, name, t))
    rows, waiting = [], []
    for r in t.rows:
        if r.asset in known:
            share, symbol, isin = known[r.asset]
            rows.append(replace(r, asset=share, symbol=symbol, isin=isin))
        else:
            waiting.append(Aside(r.line, f"{r.date:%d %b %Y} · {r.asset}", _UNKNOWN))
    more = {"broker": t.broker, "account": _code(desk, name, t), "names": {k: v[0] for k, v in known.items()}}
    days = {r.date for r in t.rows}
    idle = sum(d.weekday() > 4 for d in days)
    return t.kind, rows, t.aside + waiting, more, {"mended": t.mended, "client": t.named, "summed": t.summed, "idle": idle if idle > 2 and idle * 10 > len(days) else 0, "taken": taken}


def brokers(desk: Desk) -> list[str]:
    """Those named here, and those whose files are known."""
    return sorted({*desk.brokers(), *(t.broker for t in broker.TEMPLATES.values())}, key=str.casefold)


def _match_columns(desk: Desk, sign: str, head: list[str], few: list[list[str]], how: broker.Reading, minus: list[int], n: str, why: str = "") -> None:
    guess = how.columns
    st.markdown((f"**This looks like {how.kind}, in a form not met before.** {why} Say which column is which, and that the broker is right." if how.kind else
                 "**A file Samhita has not met.** Say which broker it is from, and which column is which.") + " It is asked once, and kept as that broker's template; the next file like it comes in by itself.")
    a, b = st.columns(2)
    names = brokers(desk)
    by = a.selectbox("Broker", names, index=names.index(how.broker) if how.broker in names else None, accept_new_options=True, placeholder="Choose, or type a new name", key=f"col_broker_{n}")
    same = bool(how.kind and by and firm(by) == firm(how.broker))       # one more form of a file known already: what was learnt from the others holds for it
    called = b.text_input("Which file it is", how.kind if same else "", placeholder="Such as Trade book", key=f"col_name_{n}_{same}", disabled=same)
    named = [h.upper() if h else f"Column {i + 1}" for i, h in enumerate(head)]          # as they are offered below
    plain_table([dict(zip(named, r)) for r in few], f"few_{n}", tall=240, fold=0)
    options = [i for i, h in enumerate(head) if h]
    chosen = {}
    for i, f in enumerate(broker.LABELS):
        if i % 3 == 0:
            cols = st.columns(3)
        got = cols[i % 3].selectbox(broker.LABELS[f], options, index=options.index(guess[f]) if guess.get(f) in options else None,
                                    format_func=lambda k: head[k].upper(), placeholder="Not in this file", key=f"col_{n}_{f}")
        if got is not None:
            chosen[f] = got
    lacks = [w for w, ok in (("the date", "date" in chosen), ("the share", {"name", "symbol", "isin"} & set(chosen)), ("the quantity", "qty" in chosen),
                             ("a price or the amount", {"price", "net", "amount"} & set(chosen))) if not ok]
    if "side" not in chosen and chosen.get("qty") in minus:
        st.caption("Without a column for buy or sell, a quantity with a minus is taken as a sale.")
    elif "side" not in chosen and not st.checkbox("There is no such column: every line in files like this is a purchase", key=f"col_buys_{n}"):
        lacks.append("which column says buy or sell")
    st.caption("A list of holdings, not of trades? It needs the columns NAME or SYMBOL, QUANTITY and AVERAGE PRICE. A statement to check against goes "
               "to Update, Check with broker.")
    lacks = ["the broker"] * (not by) + lacks
    if lacks:
        st.markdown(f"Still to choose: {', '.join(lacks)}.")
    own = f"col_own_{n}"
    if own in st.session_state and how.state != "unknown" and st.button("Leave it as it was read", key=f"col_back_{n}"):
        del st.session_state[own]
        st.rerun()
    if st.button("Save and read the file", type="primary", key=f"col_save_{n}", disabled=bool(lacks)):
        st.session_state.pop(f"col_own_{n}", None)
        attempt(lambda: desk.save_template(sign, how.kind if same else f"{by} {called.strip() or 'trades'}", chosen, by) or True, "Template kept")


# ── which share a broker's name means ────────────────────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner="Looking the shares up by the prices paid", max_entries=12, ttl=3600)
def _by_price(trades: dict[str, dict[date, tuple]], _listed) -> tuple[dict[str, list[str]], dict[str, tuple[str, str]]]:
    """Name → the symbols it can be; and the names those had in the exchange's own files."""
    from core import market
    use: set[date] = set()
    asked = {}
    for name, seen in trades.items():
        some = sorted(seen, key=lambda d: (d not in use, d))[:6]
        use |= set(some)
        asked[name] = [(d, *seen[d]) for d in some]
    days = market.days(sorted(use))
    if len(days) < len(use) / 2:
        raise ConnectionError
    got = listing.by_price(asked, days, _listed)
    seen_names = {s: (nm, i) for f in days.values() for s, nm, i in zip(f["SYMBOL"], f["NAME"], f["ISIN"])}
    return got, {s: seen_names.get(s, ("", "")) for v in got.values() for s in v}


def _told_by_price(rows: list) -> dict[str, tuple[str, str]]:
    """Name → (symbol, ISIN) of shares whose names mean nothing certain, by the prices of their trades on those days."""
    lists = listed()
    if lists.empty:
        return {}
    certain = listing.match(list({r.asset for r in rows}), lists)
    paid: dict[str, dict[date, tuple]] = {}
    for r in rows:
        if r.asset not in certain and r.kind in ("BUY", "SELL") and r.price:
            low, high = paid.setdefault(r.asset, {}).get(r.date, (r.price, r.price))
            paid[r.asset][r.date] = (min(low, r.price), max(high, r.price))
    if not paid:
        return {}
    try:
        can, files = _by_price(paid, lists)
    except ConnectionError as e:
        usage.event("source", "failed", "the exchange's past prices", why=type(e).__name__, once=True, instead="shares chosen by hand")
        return {}
    isins = dict(zip(lists["SYMBOL"], lists["ISIN"]))
    return {name: (s[0], isins.get(s[0]) or files.get(s[0], ("", ""))[1]) for name, s in can.items() if len(s) == 1}


def _taken(desk: Desk, rows: list[Row], pids: list[int], n: str, by: str = "", code: str = "", chosen: set[str] = frozenset()) -> dict[str, dict]:
    """Name in the file → the share here whose very trades it has, each said, and open to a no."""
    out, told = {}, desk.told_by_trades(rows, pids, by, code)
    at = st.expander(f"{len(told)} shares known by their trades, under other names here") if len(told) > 5 else st.container()
    for i, (name, (share, days, sure)) in enumerate(told.items()):
        if at.checkbox(f"**{_md(name)}** is **{_md(share['name'])}** here. {'One day of its trades is' if days == 1 else f'{days} days of its trades are'} in already under that name, "
                       "in the same quantity and for the same amount.", value=sure and name not in chosen, key=f"imp_same_{n}_{i}_{name}"):
            out[name] = share
    return out


def _shares(desk: Desk, t: broker.Trades, n: str, pids: list[int], code: str) -> tuple[dict[str, tuple[str, str, str]], dict]:
    """Every name in the file that is known, or that its trades or prices tell for certain, or that the reader has chosen; and those its trades told."""
    lists = listed()
    fixed: dict[str, str] = st.session_state.setdefault(f"imp_fix_{t.kind}", {})
    known = desk.know(t.kind, t.rows, lists)
    how = dict.fromkeys(known, "Known")
    blank = [r for r in t.rows if r.asset not in known]
    can: dict[str, list[str]] = {}
    if blank:
        paid: dict[str, dict[date, tuple]] = {}
        for r in blank:
            if r.exchange in ("NSE", ""):
                low, high = paid.setdefault(r.asset, {}).get(r.date, (r.price, r.price))
                paid[r.asset][r.date] = (min(low, r.price), max(high, r.price))
        try:
            can, files = _by_price(paid, lists)
        except ConnectionError as e:
            usage.event("source", "failed", "the exchange's past prices", why=type(e).__name__, once=True, instead="shares chosen by hand")
            files = {}
            st.info("The exchange's past prices could not be read just now, so shares are to be chosen by hand.")
        sure = {name: s[0] for name, s in can.items() if len(s) == 1}
        found = desk.know("", [Row(0, today(), "BUY", name, symbol=s, isin=files.get(s, ("", ""))[1]) for name, s in sure.items()], lists)
        for name, (share, symbol, isin) in found.items():
            known[name] = (listing.title(symbol, lists, files.get(sure[name], ("", ""))[0]) if share == symbol else share, symbol, isin)
            how[name] = "By the prices paid"
    if fixed:
        rows = [Row(0, today(), "BUY", name, symbol=s, isin=isin_of(s)) for name, s in fixed.items()]
        for name, got in desk.know("", rows, lists).items():
            known[name], how[name] = got, "Chosen by you"
    names = list(dict.fromkeys(r.asset for r in t.rows))
    met = [replace(r, asset=known[r.asset][0], symbol=known[r.asset][1]) if r.asset in known else r for r in t.rows]
    meant, taken = _taken(desk, met, pids, n, t.broker, code, {known[x][0] for x in fixed if x in known}), {}
    for name in names:
        if share := meant.get(known[name][0] if name in known else name):
            was = known.get(name, ("", "", ""))
            known[name] = taken[name] = (share["name"], share["symbol"] or was[1], share["isin"] or was[2])
            how[name] = "By the same trades"
    left = [x for x in names if x not in known]
    for name in left[:10]:
        with st.container(key=f"imp-share-{n}-{left.index(name)}", border=True):
            hint = [s for s in can.get(name, [])[:4]]
            s = symbol_box(f"{name}: which share is this?", "", f"imp_sh_{n}_{name}")
            if hint:
                st.caption("By its prices it could be " + ", ".join(hint) + ".")
            if s:
                fixed[name] = s.upper()
                st.rerun()
    if len(left) > 10:
        st.caption(f"{n_of(len(left) - 10, 'more share')} after these.")
    with st.expander(f"Shares in this file · {len(known)} of {len(names)} known"):
        plain_table([{"In the file": x, "In Samhita": known[x][0], "Symbol": known[x][1] or "—", "How": how[x]} for x in names if x in known], f"known_{n}")
        a, b = st.columns(2)
        wrong = a.selectbox("Correct one", [x for x in names if x in known], index=None, placeholder="Choose a name", key=f"imp_wrong_{n}")
        if wrong:
            with b:
                s = symbol_box("It is", "", f"imp_right_{n}_{wrong}")
            if s and fixed.get(wrong) != s.upper():
                fixed[wrong] = s.upper()
                st.rerun()
    return known, taken


def _one_file(desk: Desk, places: list[dict], fid: int | None, f, home: int | None = None) -> dict | None:
    """Draw one file's preview. ``home``: the portfolio its client code is registered to. Returns what to import, {} when there is nothing new, None when it cannot go in yet."""
    data, n = f.getvalue(), f.file_id           # what is chosen belongs to the file, not to its place in the list: when one is taken out the others move up
    with card(f"import-{n}", f.name if len(f.name) < 60 else f.name[:57] + "…"):
        with st.container(key=f"import-body-{n}"):
            first = st.container()              # where the file goes is said before what is in it
            try:
                got = _broker_file(desk, f.name, data, n, home) if _is_trades(f.name, data) else _record_file(desk, f.name, data, n)
                if got is None:
                    return None
                kind, rows, aside, more, said = got
                code = more.get("account", "")
                held = f"{more.get('broker', '')} {code}".strip() if code else ""
                if held and not home and desk.closed(more["broker"], code):
                    raise EntryError(f"{held} is the account of a portfolio that is not open to you, so this file cannot go elsewhere.")
                trades, places_of = desk.where(rows)
                fits = None
                if home:
                    p = desk.portfolio(home)
                    name, pid = p["name"], home
                    with first.container(key=f"import-home-{n}", horizontal=True, vertical_alignment="center"):
                        st.markdown(f"Goes to **{_md(name)}**: {_md(held)} is its account.")
                        if desk.can(home, "write"):
                            st.button("Open its form", key=f"imp_form_{n}", type="tertiary", on_click=_form_of, args=(home,))
                    if p["locked"] or not desk.can(home, "import"):
                        raise EntryError(f"{name} is locked. Unlock it on its form to bring this file in." if p["locked"] else f"You do not have the right to import into {name}.")
                else:
                    mine = [p["name"] for p in places if p["family_id"] == fid]
                    full = guess = mprofit.portfolio_name(f.name)
                    family = str(st.session_state.get("imp_family") or "").strip()
                    if family and full.casefold().startswith(family.casefold() + " "):      # MProfit puts the family's name before the portfolio's
                        guess = full[len(family):].strip()
                    same = next((m for m in mine if m.casefold() in (full.casefold(), guess.casefold())), None)
                    options = mine + ([guess] if guess and not same else [])
                    names_of = {p["id"]: p["name"] for p in places if p["family_id"] == fid}
                    fits = next((names_of[p] for p, k in places_of.most_common(1) if p in names_of and 2 * k >= trades), None) if not same else None
                    start = same or fits or guess or (mine[0] if len(mine) == 1 and not code else None)
                    name = first.selectbox("Portfolio", options, index=options.index(start) if start else None, accept_new_options=True,
                                        placeholder="Choose, or type a new name", key=f"imp_pid_{n}_{fid}",
                                        help="One for each demat account: tax law matches sales to purchases account by account. For a name of your own, "
                                             "type it and choose “Add”; Enter alone may take the one suggested.")
                    pid = next((p["id"] for p in places if p["family_id"] == fid and name and p["name"].casefold() == name.strip().casefold()), None)
                plan = desk.plan(pid, rows, more.get("broker", ""), code)
            except REFUSALS as e:
                st.error(str(e))
                return None
            if fits and name == fits:
                first.caption(f"{fits} was chosen because most of these trades are there already.")
            other, k = next(((p, k) for p, k in places_of.most_common() if p != pid), (None, 0))
            if name and k >= 3 and 2 * k >= trades and k > places_of[pid]:
                st.warning(f"{k:,} of these {trades:,} are already in {desk.portfolio(other)['name']}, on the same days and for the same amounts. Bringing them in here would count them twice.")
            if held and not home:
                like = next((c for c in desk.clients() if c["code"] == code), None)
                first.caption(f"{held}{', ' + said['client'] + ',' if said.get('client') else ''} is not registered yet." + (f" It will be kept as {name}'s account, and its next file will come here by itself." if name else " Say whose it is, once.")
                           + (f" {desk.portfolio(like['portfolio_id'])['name']} has the same code with {like['broker']}: if that is the same broker, correct its name on that portfolio's form." if like else ""))
            if more.get("broker") and not code:
                st.caption("No client code was found in this file, so its portfolio has to be chosen each time.")
            aside = sorted([*aside, *plan.aside], key=lambda a: a.line)
            alike, differs = _preview(kind, rows, aside, plan, n, said, bool(name))
            if not name:
                return None
            new = len(plan.fresh) + (len(plan.alike) if alike else 0) + (len(plan.differs) if differs else 0)
            if code and not home and pid and not new and desk.can(pid, "write") and more.get("broker"):       # nothing to import, and still something learnt
                if st.button(f"Keep {held} as {name}'s account", key=f"imp_keep_{n}"):
                    def keep() -> bool:
                        desk.add_client(pid, more["broker"], code)
                        if said.get("taken"):
                            desk.learn(pid, kind, said["taken"])
                        return True
                    attempt(keep, "Broker account kept")
            elif home and not new and said.get("taken"):
                if st.button("Keep these names for its next file", key=f"imp_names_{n}"):
                    attempt(lambda: desk.learn(home, kind, said["taken"]) or True, "Names kept")
            return {"pid": home, "portfolio": name.strip(), "rows": rows, "file": f.name, "kind": kind, "aside": len(aside) - len(plan.aside), "alike": alike, "differs": differs,
                    "new": new, "held": held, **more} if new else {}


def _form_of(pid: int) -> None:
    st.session_state["_dialog"] = {"kind": "set:portfolio", "id": pid}


def _some(names: list[str], most: int = 6) -> str:
    names = list(dict.fromkeys(names))
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def _preview(kind: str, rows: list[Row], aside: list[Aside], plan: Plan, n: str, said: dict, placed: bool = True) -> tuple[bool, bool]:
    days = f"{min(r.date for r in rows):%d %b %Y} to {max(r.date for r in rows):%d %b %Y}" if rows else "no rows"
    fills = sum(len(r.marks) for r, _ in plan.fresh)
    st.markdown(f"**{kind}** · {days} · **{f'{len(plan.fresh):,} new' if plan.fresh and placed else 'nothing new' if placed else f'{len(plan.fresh):,} to bring in'}**" + (f" from {n_of(fills, 'trade')}" if fills else "")
                + (f", {plan.already:,} trade{'' if plan.already == 1 else 's'} already here" if plan.already else "") * placed
                + (f", {len(plan.alike):,} already here from another file or by hand" if plan.alike else "") * placed
                + (f", {len(aside):,} skipped" if aside else "") + ("." if placed else ". Choose the portfolio to see what is new."))      # nothing has been compared yet
    notes = []
    if fills > len(plan.fresh):
        notes.append({"kind": "info", "title": "Joined by day", "body": "A share's trades on one day become one purchase or one sale at their average price, "
                      "as in MProfit. Every trade's number is kept, so a file that repeats some of them adds only the rest."})
    if unsure := said.get("unsure"):
        notes.append({"kind": "info", "title": "Names to look at", "body": f"{n_of(len(unsure), 'name')} mean{'s' if len(unsure) == 1 else ''} no listed share for certain: {', '.join(unsure[:12])}"
                      + ("…" if len(unsure) > 12 else "") + ". If one is here already under another name, press Correct on its page in Holdings "
                      "after importing, and join the two. Those held with no price also stand under Unresolved."})
    if said.get("mended"):
        notes.append({"kind": "warning", "title": "Lines mended", "body": f"The cells of {n_of(said['mended'], 'line')} had moved in the broker's file. Quantity, amount and side "
                      "were read from the other cells; the price is the one after brokerage. Look for “Mended” in their note."})
    tried, off = said.get("summed", (0, 0))
    if off * 5 > tried:
        notes.append({"kind": "warning", "title": "Amounts that do not agree", "body": f"Quantity × price is not the file's own amount in {off:,} of its {tried:,} lines. Look at the lines before importing."})
    if said.get("idle"):
        notes.append({"kind": "warning", "title": "Days to check", "body": f"{said['idle']} of its days {'is a Saturday or Sunday' if said['idle'] == 1 else 'are Saturdays or Sundays'}, when the exchanges are shut but for a few special sessions. Day and month may be the other way round in this file."})
    if plan.differs:
        notes.append({"kind": "warning", "title": "Not matching", "body": f"{n_of(len(plan.differs), 'line')} of a share and day already here from another file, "
                      f"in another quantity. {'It is' if len(plan.differs) == 1 else 'They are'} left out unless you tick the box below."})
    if plan.shorts and plan.fresh:
        notes.append({"kind": "warning", "title": "Sales with no purchase", "body": f"{n_of(len(plan.shorts), 'sale')} in this record ({_some([a for _, a, *_ in plan.shorts])}): "
                      + ("shares bought before this file begins, or allotted in an IPO. Import the earlier years too, or enter the purchases; until then "
                         "they stand under Unresolved." if fills or "mended" in said else "most often shares allotted in an IPO. They come in, and stand "
                         "under Unresolved until the purchase is entered.")})
    if plan.odd:
        notes.append({"kind": "warning", "title": "Amounts to check", "body": f"{n_of(len(plan.odd), 'line')} with an amount more than 5% away from quantity × price: "
                      + "; ".join(f"{r.asset}, {r.date:%d %b %Y}, {count(r.qty)} at ₹{money(r.price)} would be ₹{money(r.qty * r.price)}, and the file has ₹{money(r.amount)}" for r in plan.odd[:4])
                      + ("; and more, under See the lines" if len(plan.odd) > 4 else "") + ". They come in as they are, and stand under Unresolved."})
    others = [a for a in aside if "not held in Samhita yet" in a.why]
    if unknown := [a for a in aside if a.why == _UNKNOWN]:
        notes.append({"kind": "warning", "title": "Shares not known", "body": f"{n_of(len(unknown), 'trade waits until its share is', 'trades wait until their share is')} chosen above. Those "
                      "left will come in when the file is read again."})
    if undone := [a for a in aside if a.why.startswith(broker.NOT_DONE)]:
        notes.append({"kind": "info", "title": "Orders not carried out", "body": f"{n_of(len(undone), 'line')} of this file {'is an order' if len(undone) == 1 else 'are orders'} that never became a trade. There is nothing to enter for {'it' if len(undone) == 1 else 'them'}."})
    if rest := [a for a in aside if a not in others and a not in unknown and a not in undone]:
        notes.append({"kind": "warning", "title": "To be entered by hand", "body": f"{len(rest)} line{'' if len(rest) == 1 else 's'} of this file could not be read: "
                      + "; ".join(f"{a.what}. {a.why}" for a in rest[:4]) + (f"; and {len(rest) - 4} more, under See the lines." if len(rest) > 4 else ".")})
    if others:
        notes.append({"kind": "info", "title": "Skipped for now", "body": f"{n_of(len(others), 'line')} for an NCD, a deposit or the like. Samhita holds shares and "
                      "ETFs at present. The same file can be read again later."})
    render_notice_rail(notes)
    alike = differs = False
    if plan.differs:
        differs = st.checkbox(f"Also bring in the {n_of(len(plan.differs), 'line that does not match', 'lines that do not match')} what is here", key=f"imp_differs_{n}")
    with st.expander("See the lines"):
        tabs = {"New": [r for r, _ in plan.fresh][::-1], "To check": plan.odd, "Not matching": plan.differs,
                "Already here": [r for r, _ in plan.alike], "Sales with no purchase": plan.shorts, "Skipped": aside}
        some = [k for k, v in tabs.items() if v] or ["New"]
        view = settled(f"imp_view_{n}", some)
        if len(some) > 1:
            st.segmented_control("Show", some, key=f"imp_view_{n}", label_visibility="collapsed")
        chosen = tabs[view]
        if chosen and isinstance(chosen[0], Row):
            lines = [{"Share": r.asset, "Kind": KINDS[r.kind], "Date": f"{r.date:%d %b %Y}", "Quantity": f"{count(r.qty)} after it" if r.kind == "SPLIT" else count(r.qty), "Price": money(r.price),
                                "Amount": money(r.amount)} for r in chosen[:300]]
        elif chosen and view == "Not matching" or chosen and chosen is plan.differs:
            lines = [{"Share": r.asset, "Kind": KINDS[r.kind], "Date": f"{r.date:%d %b %Y}", "In the file": count(r.qty), "Here": count(q)}
                               for r, _, q in chosen[:300]]
        elif chosen and isinstance(chosen[0], Aside):
            lines = [{"Line": a.what, "Why": a.why} for a in chosen[:300]]
        else:
            lines = [{"Share": a, "Date": f"{d:%d %b %Y}", "Quantity": count(q), "Amount": money(m)} for d, a, q, m in chosen]
        plain_table(lines, f"lines_{n}_{slug(view)}")
        if len(chosen) > 300:
            st.caption(f"The first 300 of {len(chosen):,}.")
        if plan.alike:          # kept in here: beside the button, one tick would double them all unnoticed
            alike = st.checkbox(f"Bring in the {n_of(len(plan.alike), 'line')} already here once more: {'it is another trade' if len(plan.alike) == 1 else 'they are other trades'}, of the same share, day and quantity", key=f"imp_alike_{n}")
    return alike, differs


# ── symbols ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _mine(desk: Desk) -> set[int]:
    return {p["id"] for p in writable(desk)} | {p["id"] for p in writable(desk, "import")}


def _held_blank(desk: Desk) -> list[dict]:
    assets = desk.assets()
    held = {a for p in _mine(desk) for a in desk.book(p).lots}
    return [assets[a] for a in sorted(held, key=lambda a: assets[a]["name"]) if not assets[a]["symbol"]]


def match_symbols(desk: Desk, only: set[str] | None = None) -> int:
    """Give each share the symbol its name means, or that the prices paid for it tell, where that is certain. Yahoo is asked of those held alone.
    ``only``: these names, so that a file of three trades does not look up every share of long ago again."""
    assets = desk.assets()
    blank = {k for k, a in assets.items() if not a["symbol"] and (only is None or a["name"].casefold() in only)}
    trades = [Row(0, t.date, t.kind, assets[t.asset]["name"], t.qty, t.price) for p in _mine(desk) for t in desk.txns(p) if t.asset in blank]
    if not trades:
        return 0
    ids = {assets[t]["name"]: t for t in assets}
    names = list({r.asset for r in trades})
    out = {ids[n]: v for n, v in (_told_by_price(trades) | listing.match(names, listed())).items()}
    for a in [a for a in _held_blank(desk) if a["id"] in blank and a["id"] not in out][:40]:
        if symbol := listing.ask_yahoo(a["name"]):
            out[a["id"]] = (symbol, isin_of(symbol))
    if out:
        desk.set_symbols(out)
    return len(out)


_LOG = [dict(k="name", label="File"), dict(k="place", label="Portfolio"), dict(k="kind", label="Template"), dict(k="on", label="Imported on"), dict(k="read", label="Lines", num=True), dict(k="aside", label="Skipped", num=True),
        dict(k="added", label="Added", num=True, keep=True), dict(k="do", label="", act=True, keep=True)]


def _log(desk: Desk) -> None:
    rows = desk.imports()
    if not rows:
        return
    out = [{"id": str(r["id"]), "plain": True, "when": f"{r['portfolio']} · {when(r['at'])}", "sort": {"on": r["id"], "read": r["rows"], "aside": r["aside"], "added": r["added"]},
            "cells": {"name": r["file"], "place": r["portfolio"], "kind": r["kind"], "on": when(r["at"]), "read": f"{r['rows']:,}", "aside": f"{r['aside']:,}", "added": f"{r['added']:,}",
                      "do": "Undo" if not r["undone_at"] and desk.can(r["portfolio_id"], "import") and not desk.portfolio(r["portfolio_id"])["locked"] else ""}}
           for r in rows if not r["undone_at"]]
    gone = [{"id": str(r["id"]), "plain": True, "when": f"{r['portfolio']} · undone {when(r['undone_at'])}", "sort": {"on": r["id"], "read": r["rows"], "aside": r["aside"], "added": 0},
             "cells": {"name": r["file"], "place": r["portfolio"], "kind": r["kind"], "on": when(r["at"]), "read": f"{r['rows']:,}", "aside": f"{r['aside']:,}", "added": "0"}} for r in rows if r["undone_at"]]
    groups = [{"id": "in", "label": "", "cells": {}, "rows": out}] if not gone else [
        {"id": "in", "label": "In the record", "cells": {"name": "In the record"}, "rows": out}, {"id": "gone", "label": "Undone", "closed": True, "cells": {"name": ["Undone", str(len(gone))]}, "rows": gone}]
    with card("import-log", "Import history", meta=n_of(len(rows), "file"), note=_upto(desk)):
        pressed = ledger_table(_LOG, groups, key="import_log", tall=360, search="Search files" if len(rows) > 12 else "")
    if pressed and pressed[0] == "do":
        st.session_state["_dialog"] = {"kind": "undo", "what": "import", "id": int(pressed[1])}
