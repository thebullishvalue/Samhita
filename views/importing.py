"""Bringing files in: read, show what would happen, then do it. Nothing is saved before it has been shown."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import streamlit as st

from core import importers, listing
from core.importers import broker, mprofit
from core.ledger import KINDS, Aside, Desk, NothingNew, Plan, Row
from ui.components import panel, render_data_table, render_empty_state, render_notice_rail, render_table_panel, render_top_bar
from views.common import REFUSALS, apart, attempt, count, go, money, scope, scope_family, today, when, writable
from views.portfolio import JOIN_NOTE, _md, isin_of, join, listed, symbol_box


def render(desk: Desk) -> None:
    render_top_bar(eyebrow="Page", target="IMPORT", status_label="SHARES AND ETFS", status_tone="neutral")
    places = writable(desk, "import")
    if not places and not desk.is_admin:
        render_empty_state("Importing is not open to you", "Whoever manages Samhita can allow it, for each family.", eyebrow="Import")
        return
    _after(desk)
    _files(desk, places)
    _symbols(desk)
    _twins(desk)
    _log(desk)


def _files(desk: Desk, places: list[dict]) -> None:
    files = st.file_uploader(
        "Files", type=["csv", "xlsx"], accept_multiple_files=True, key=f"up_{st.session_state.get('_up', 0)}",
        help="MProfit: open a portfolio, View all transactions, All to date, Export. One file for each portfolio; choose them all "
             "together. A broker's trade file: Zerodha's tradebook and Trade History Cash are known; for any other you match its columns once. "
             "Or a list of holdings in Excel, with ASSET NAME, QUANTITY and AVERAGE PRICE.")
    if not files:
        st.caption("MProfit's transaction export, a broker's trade file, or a list of holdings as opening balances; several at once if you like. "
                   "A file read twice adds nothing, and neither do trades already here from another file.")
        return
    at = scope(desk)
    families = {f["id"]: f["name"] for f in desk.families()}
    now = families.get(scope_family(desk, at)) if at else None
    for f in files:                     # a client's file goes where it went before
        t = None
        if _is_trades(f.name, f.getvalue()):
            kind, sign, *_ = _shape(f.name, f.getvalue())
            kind, columns = (kind, {}) if kind else desk.templates().get(sign, ("", {}))
            t = _trades(f.name, f.getvalue(), tuple(columns.items()), kind) if kind else None
        if t and t.account and (pid := desk.account(t.kind, t.account)):
            now = families.get(desk.portfolio(pid)["family_id"], now)
            break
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
    if st.button(f"Import {total:,} transaction{'' if total == 1 else 's'}", type="primary", disabled=blocked or not family, width="stretch"):
        attempt(lambda: _do(desk, family, fid, todo), rerun=False)
        if st.session_state.get("_imported"):
            st.session_state["_said"] = st.session_state.pop("_imported")
            st.session_state["_up"] = st.session_state.get("_up", 0) + 1
            st.rerun()


def _do(desk: Desk, family: str, fid: int | None, todo: list[dict]) -> None:
    done, added, left = 0, 0, 0
    try:
        if fid is None:
            fid = desk.add_family(family)
        for r in todo:
            pid = next((p["id"] for p in desk.portfolios(fid) if p["name"].casefold() == r["portfolio"].casefold()), None)
            if pid is None:
                pid = desk.save_portfolio(fid, r["portfolio"])
            n = 0
            try:                        # two files brought in together may hold the same trades: the second adds what the first did not
                iid = desk.import_rows(pid, r["rows"], r["file"], r["kind"], r["aside"], r["alike"], r["differs"],
                                       r.get("broker", ""), r.get("account", ""), r.get("names"))
                n = next(x["added"] for x in desk.imports() if x["id"] == iid)
            except NothingNew:
                pass
            done, added, left = done + 1, added + n, left + max(0, r["new"] - n)
    finally:                            # what went in stays in, and is said, whatever stopped the rest
        if done:
            st.session_state["scope"] = ("family", fid)
            st.session_state["_imported"] = f"{done} of {len(todo)} files imported" if done < len(todo) else "Imported"
            st.session_state["_after"] = (fid, added, left)
            match_symbols(desk)


def _after(desk: Desk) -> None:
    """What the last import did, and where to go from it."""
    fid, added, left = st.session_state.get("_after") or (None, 0, 0)
    if fid not in {f["id"] for f in desk.families()}:
        return
    render_notice_rail([{"kind": "success", "title": "Imported", "body": f"{added:,} transaction{'' if added == 1 else 's'} came in." + (
        f" {left:,} left out, because another of these files had already brought the same share and day. Add that file again to see them." if left else "")}])
    with st.container(key="import-after", horizontal=True, gap="small"):
        if st.button("View what came in", type="primary"):
            st.session_state.pop("_after")
            go("portfolio", scope=("family", fid), holding=None)
        if any(p["family_id"] == fid for p in writable(desk)) and st.button("Find corporate actions"):
            st.session_state.pop("_after")
            go("actions", scope=("family", fid), _ca_asset=None, ca_view="From the exchange")
        if st.button("Reconcile with the broker"):
            st.session_state.pop("_after")
            go("tools", tool="Reconcile")


def _record_file(desk: Desk, name: str, data: bytes, n: int) -> tuple | None:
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
        return kind, desk.settle(rows, listed(), ours), aside, {}, {"unsure": unsure}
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
def _shape(name: str, data: bytes) -> tuple[str, str, list[str], list[list[str]], dict[str, int], list[int]]:
    """(its known kind, its heading as one text, the heading, a few lines, which column seems to be which, the columns with a minus)."""
    s = importers.trades(name, data)[0]
    return (s.kind, s.sign, s.head, [["" if c is None or c != c else str(c) for c in cells] for _, cells in s.lines[:4]], broker.sense(s),
            [i for i in range(len(s.head)) if broker.has_minus(s, i)])


@st.cache_data(**_KEPT)
def _trades(name: str, data: bytes, columns: tuple = (), kind: str = "") -> broker.Trades | None:
    try:
        return broker.read(importers.trades(name, data), dict(columns) or None, kind)
    except REFUSALS:
        return None


def _broker_file(desk: Desk, name: str, data: bytes, n: int) -> tuple | None:
    """(kind, rows, lines left aside, what to remember, what to say) of a broker's trades; None while something must be chosen."""
    kind, sign, head, few, guess, minus = _shape(name, data)
    columns: dict[str, int] = {}
    if not kind:
        kept = desk.templates().get(sign)
        if kept is None:
            _match_columns(desk, sign, head, few, guess, minus, n)
            return None
        kind, columns = kept
        with st.container(key=f"import-kept-{n}", horizontal=True, vertical_alignment="center"):
            st.caption(f"Read as “{kind}”. " + " · ".join(f"{broker.LABELS[f]}: {head[i].capitalize()}" for f, i in columns.items() if i < len(head)))
            if st.button("Match its columns again", key=f"col_again_{n}"):
                attempt(lambda: desk.forget_template(sign) or True)
    t = _trades(name, data, tuple(columns.items()), kind)
    if t is None:
        st.error("No trades could be read from this file.")
        return None
    if listed().empty and set(r.asset for r in t.rows) - set(desk.know(t.kind, t.rows, listed())):
        st.error("The exchange's list of shares could not be read just now, and this file has shares it is needed for. Try again in a minute.")
        return None
    known, prices = _shares(desk, t, n)
    rows, waiting = [], []
    for r in t.rows:
        if r.asset in known:
            share, symbol, isin = known[r.asset]
            rows.append(replace(r, asset=share, symbol=symbol, isin=isin))
        else:
            waiting.append(Aside(r.line, f"{r.date:%d %b %Y} · {r.asset}", _UNKNOWN))
    more = {"broker": t.broker, "account": t.account, "names": {k: v[0] for k, v in known.items()}}
    return t.kind, rows, t.aside + waiting, more, {"mended": t.mended}


def _match_columns(desk: Desk, sign: str, head: list[str], few: list[list[str]], guess: dict[str, int], minus: list[int], n: int) -> None:
    import pandas as pd
    st.markdown("**A file Samhita has not met.** Say which column is which. It is asked once; the next file like this comes in by itself.")
    render_data_table(pd.DataFrame(few, columns=[h or f"column {i + 1}" for i, h in enumerate(head)]).loc[:, lambda d: ~d.columns.duplicated()], max_height=200)
    options = [i for i, h in enumerate(head) if h]
    chosen = {}
    for i, f in enumerate(broker.LABELS):
        if i % 3 == 0:
            cols = st.columns(3)
        got = cols[i % 3].selectbox(broker.LABELS[f], options, index=options.index(guess[f]) if guess.get(f) in options else None,
                                    format_func=lambda k: head[k].capitalize(), placeholder="Not in this file", key=f"col_{n}_{f}")
        if got is not None:
            chosen[f] = got
    called = st.text_input("Name for this kind of file", placeholder="The broker, and which statement", key=f"col_name_{n}")
    lacks = [w for w, ok in (("the date", "date" in chosen), ("the share", {"name", "symbol", "isin"} & set(chosen)), ("the quantity", "qty" in chosen),
                             ("a price or the amount", {"price", "net", "amount"} & set(chosen))) if not ok]
    if "side" not in chosen and chosen.get("qty") in minus:
        st.caption("Without a column for buy or sell, a quantity with a minus is taken as a sale.")
    elif "side" not in chosen and not st.checkbox("There is no such column: every line in files like this is a purchase", key=f"col_buys_{n}"):
        lacks.append("which column says buy or sell")
    st.caption("A list of holdings, not of trades? It needs the columns NAME or SYMBOL, QUANTITY and AVERAGE PRICE. A statement to check against goes "
               "to Tools → Reconcile.")
    if lacks:
        st.markdown(f"Still to choose: {', '.join(lacks)}.")
    if st.button("Save and read the file", type="primary", key=f"col_save_{n}", disabled=bool(lacks)):
        attempt(lambda: desk.save_template(sign, called, chosen) or True, "Columns matched")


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
    except ConnectionError:
        return {}
    isins = dict(zip(lists["SYMBOL"], lists["ISIN"]))
    return {name: (s[0], isins.get(s[0]) or files.get(s[0], ("", ""))[1]) for name, s in can.items() if len(s) == 1}


def _shares(desk: Desk, t: broker.Trades, n: int) -> tuple[dict[str, tuple[str, str, str]], dict]:
    """Every name in the file that is known, or that its prices tell for certain, or that the reader has chosen."""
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
        except ConnectionError:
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
        st.caption(f"{len(left) - 10} more after these.")
    with st.expander(f"Shares in this file · {len(known)} of {len(names)} known"):
        import pandas as pd
        render_data_table(pd.DataFrame([{"In the file": x, "In Samhita": known[x][0], "Symbol": known[x][1] or "—", "How": how[x]} for x in names if x in known]),
                          max_height=320)
        a, b = st.columns(2)
        wrong = a.selectbox("Correct one", [x for x in names if x in known], index=None, placeholder="Choose a name", key=f"imp_wrong_{n}")
        if wrong:
            with b:
                s = symbol_box("It is", "", f"imp_right_{n}_{wrong}")
            if s and fixed.get(wrong) != s.upper():
                fixed[wrong] = s.upper()
                st.rerun()
    return known, can


def _one_file(desk: Desk, places: list[dict], fid: int | None, f, n: int) -> dict | None:
    """Draw one file's preview. Returns what to import, {} when there is nothing new, None when it cannot go in yet."""
    data = f.getvalue()
    with panel(f"import-{n}", f.name if len(f.name) < 60 else f.name[:57] + "…"):
        with st.container(key=f"import-body-{n}"):
            try:
                got = _broker_file(desk, f.name, data, n) if _is_trades(f.name, data) else _record_file(desk, f.name, data, n)
                if got is None:
                    return None
                kind, rows, aside, more, said = got
                mine = [p["name"] for p in places if p["family_id"] == fid]
                full = guess = mprofit.portfolio_name(f.name)
                family = str(st.session_state.get("imp_family") or "").strip()
                if family and full.casefold().startswith(family.casefold() + " "):      # MProfit puts the family's name before the portfolio's
                    guess = full[len(family):].strip()
                before = desk.account(kind, more["account"]) if more.get("account") else None
                same = next((p["name"] for p in places if p["id"] == before and p["family_id"] == fid), None) or next(
                    (m for m in mine if m.casefold() in (full.casefold(), guess.casefold())), None)
                options = mine + ([guess] if guess and not same else [])
                start = same or guess or (mine[0] if len(mine) == 1 and not more.get("account") else None)
                name = st.selectbox("Portfolio", options, index=options.index(start) if start else None, accept_new_options=True,
                                    placeholder="Choose, or type a new name", key=f"imp_pid_{n}_{fid}",
                                    help="One for each demat account: tax law matches sales to purchases account by account. For a name of your own, "
                                         "type it and choose “Add”; Enter alone may take the one suggested.")
                pid = next((p["id"] for p in places if p["family_id"] == fid and name and p["name"].casefold() == name.strip().casefold()), None)
                plan = desk.plan(pid, rows)
            except REFUSALS as e:
                st.error(str(e))
                return None
            if more.get("account"):
                st.caption(f"Client {more['account']} in this file." + (" Remembered for the next one." if before and before == pid else ""))
                if before and pid != before:
                    st.warning("This client's trades went to another portfolio before. Importing them here too would count them twice.")
            aside = sorted([*aside, *plan.aside], key=lambda a: a.line)
            alike, differs = _preview(kind, rows, aside, plan, n, said)
            if not name:
                return None
            new = len(plan.fresh) + (len(plan.alike) if alike else 0) + (len(plan.differs) if differs else 0)
            return {"portfolio": name.strip(), "rows": rows, "file": f.name, "kind": kind, "aside": len(aside) - len(plan.aside), "alike": alike, "differs": differs,
                    "new": new, **more} if new else {}


def _some(names: list[str], most: int = 6) -> str:
    names = list(dict.fromkeys(names))
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def _preview(kind: str, rows: list[Row], aside: list[Aside], plan: Plan, n: int, said: dict) -> tuple[bool, bool]:
    days = f"{min(r.date for r in rows):%d %b %Y} to {max(r.date for r in rows):%d %b %Y}" if rows else "no rows"
    fills = sum(len(r.marks) for r, _ in plan.fresh)
    st.markdown(f"**{kind}** · {days} · **{len(plan.fresh):,} new**" + (f" from {fills:,} trades" if fills else "") + f", {plan.already:,} already here"
                + (f", {len(aside):,} left aside" if aside else ""))
    notes = []
    if fills > len(plan.fresh):
        notes.append({"kind": "info", "title": "Joined by day", "body": "A share's trades on one day become one purchase or one sale at their average price, "
                      "as in MProfit. Every trade's number is kept, so a file that repeats some of them adds only the rest."})
    if unsure := said.get("unsure"):
        notes.append({"kind": "info", "title": "Names to look at", "body": f"{len(unsure)} mean{'s' if len(unsure) == 1 else ''} no listed share for certain: {', '.join(unsure[:12])}"
                      + ("…" if len(unsure) > 12 else "") + ". If one is here already under another name, open it on the Portfolio page after importing, "
                      "and join the two under Name and symbol."})
    if said.get("mended"):
        notes.append({"kind": "warning", "title": "Lines mended", "body": f"{said['mended']} whose cells had moved in the broker's file. Quantity, amount and side "
                      "were read from the other cells; the price is the one after brokerage. Look for “Mended” in their note."})
    if plan.differs:
        notes.append({"kind": "warning", "title": "Not matching", "body": f"{len(plan.differs)} where that share and day is already here from another file, "
                      "in another quantity. They are left out unless you tick them below."})
    if plan.shorts:
        notes.append({"kind": "warning", "title": "Sales with no purchase", "body": f"{len(plan.shorts)} in this record ({_some([a for _, a, *_ in plan.shorts])}): "
                      + ("shares bought before this file begins, or allotted in an IPO. Import the earlier years too, or enter the purchases; until then "
                         "they are listed on the Portfolio page." if fills or "mended" in said else "most often shares allotted in an IPO. They come in, and are listed "
                         "on the Portfolio page until the purchase is entered.")})
    if plan.odd:
        notes.append({"kind": "warning", "title": "Amounts to check", "body": f"{len(plan.odd)} where the amount is more than 5% away from quantity × price: "
                      + "; ".join(f"{r.asset}, {r.date:%d %b %Y}, {count(r.qty)} at ₹{money(r.price)} would be ₹{money(r.qty * r.price)}, and the file has ₹{money(r.amount)}" for r in plan.odd[:4])
                      + ("; and more, under See the lines" if len(plan.odd) > 4 else "") + ". They come in as they are; edit them afterwards."})
    others = [a for a in aside if "not held in Samhita yet" in a.why]
    if unknown := [a for a in aside if a.why == _UNKNOWN]:
        notes.append({"kind": "warning", "title": "Shares not known", "body": f"{len(unknown)} trades wait until their share is chosen above. Those "
                      "left will come in when the file is read again."})
    if rest := [a for a in aside if a not in others and a not in unknown]:
        notes.append({"kind": "warning", "title": "To be entered by hand", "body": f"{len(rest)} line{'' if len(rest) == 1 else 's'} of this file could not be read: "
                      + "; ".join(f"{a.what}. {a.why}" for a in rest[:4]) + (f"; and {len(rest) - 4} more, under See the lines." if len(rest) > 4 else ".")})
    if others:
        notes.append({"kind": "info", "title": "Left aside for now", "body": f"{len(others)} NCD, deposit or other lines. Samhita holds shares and "
                      "ETFs at present. The same file can be read again later."})
    render_notice_rail(notes)
    alike = differs = False
    if plan.alike:
        alike = st.checkbox(f"Also bring in {len(plan.alike)} that are already here, typed by hand or from another file", key=f"imp_alike_{n}")
    if plan.differs:
        differs = st.checkbox(f"Also bring in {len(plan.differs)} that do not match what is here", key=f"imp_differs_{n}")
    with st.expander("See the lines"):
        import pandas as pd
        tabs = {"New": [r for r, _ in plan.fresh][::-1], "To check": plan.odd, "Not matching": plan.differs,
                "Already here": [r for r, _ in plan.alike], "Sales with no purchase": plan.shorts, "Left aside": aside}
        view = st.segmented_control("Show", [k for k, v in tabs.items() if v] or ["New"], key=f"imp_view_{n}", label_visibility="collapsed")
        chosen = tabs.get(view or next((k for k, v in tabs.items() if v), "New"), [])
        if chosen and isinstance(chosen[0], Row):
            df = pd.DataFrame([{"Asset": r.asset, "Kind": KINDS[r.kind], "Date": f"{r.date:%d %b %Y}", "Quantity": f"{count(r.qty)} after it" if r.kind == "SPLIT" else count(r.qty), "Price": money(r.price),
                                "Amount": money(r.amount)} for r in chosen[:300]])
        elif chosen and view == "Not matching" or chosen and chosen is plan.differs:
            df = pd.DataFrame([{"Asset": r.asset, "Kind": KINDS[r.kind], "Date": f"{r.date:%d %b %Y}", "In the file": count(r.qty), "Here": count(q)}
                               for r, _, q in chosen[:300]])
        elif chosen and isinstance(chosen[0], Aside):
            df = pd.DataFrame([{"Line": a.what, "Why": a.why} for a in chosen[:300]])
        else:
            df = pd.DataFrame([{"Asset": a, "Date": f"{d:%d %b %Y}", "Quantity": count(q), "Amount": money(m)} for d, a, q, m in chosen])
        render_data_table(df, max_height=360)
        if len(chosen) > 300:
            st.caption(f"The first 300 of {len(chosen):,}.")
    return alike, differs


# ── symbols ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _mine(desk: Desk) -> set[int]:
    return {p["id"] for p in writable(desk)} | {p["id"] for p in writable(desk, "import")}


def _held_blank(desk: Desk) -> list[dict]:
    assets = desk.assets()
    held = {a for p in _mine(desk) for a in desk.book(p).lots}
    return [assets[a] for a in sorted(held, key=lambda a: assets[a]["name"]) if not assets[a]["symbol"]]


def match_symbols(desk: Desk) -> int:
    """Give each share the symbol its name means, or that the prices paid for it tell, where that is certain. Yahoo is asked of those held alone."""
    assets = desk.assets()
    trades = [Row(0, t.date, t.kind, assets[t.asset]["name"], t.qty, t.price) for p in _mine(desk) for t in desk.txns(p) if not assets[t.asset]["symbol"]]
    if not trades:
        return 0
    ids = {assets[t]["name"]: t for t in assets}
    names = list({r.asset for r in trades})
    out = {ids[n]: v for n, v in (_told_by_price(trades) | listing.match(names, listed())).items()}
    for a in [a for a in _held_blank(desk) if a["id"] not in out][:40]:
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


def _twins(desk: Desk) -> None:
    pairs = [(a, b) for a, b in desk.twins(listed()) if desk.is_admin or all(desk.can(p, "write") for p in desk.rights())]
    if not pairs:
        return
    with panel("import-twins", "The same share twice", meta=f"{len(pairs)} found"):
        with st.container(key="import-twins-body"):
            st.caption("These have one symbol or ISIN and two names. " + JOIN_NOTE)
            for keep, drop in pairs[:10]:
                with st.container(key=f"twin-{drop['id']}", horizontal=True, vertical_alignment="center"):
                    st.markdown(f"{_md(drop['name'])} → **{_md(keep['name'])}** · {_md(keep['symbol'] or keep['isin'] or drop['symbol'] or 'by its name')}")
                    if st.button("Join", key=f"join_{drop['id']}"):
                        attempt(lambda: join(desk, drop["id"], keep["id"]), "Shares joined")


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
            pick = st.selectbox("Undo an import", live, index=None, placeholder="Choose the import to undo", label_visibility="collapsed",
                                format_func=apart(live, lambda r: f"{r['portfolio']} · {r['added']:,} added · {r['file']}", lambda r: when(r["at"])))
            if st.button("Undo it", disabled=pick is None):
                attempt(lambda: desk.undo_import(pick["id"]), "Import undone")
