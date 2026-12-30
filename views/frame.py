"""The frame round every page of the ledger: the seven places, the header, and the address of what is open.

An address names the place and what is open in it: ``/holdings?at=portfolio-2&share=14&tab=price``. The reader's own steps within a place are
added to the browser's history, so Back closes a share; everything else rewrites the present entry, so Back never returns to the page just left.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from contextlib import nullcontext
from datetime import date
from urllib.parse import quote, urlencode

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from core.engine import ZERO
from core.ledger import Desk, Scope
from core.performance import BY
from core.statements import KINDS_OF
from ui.theme import unseen
from views import gate, reports, risk, tools
from views.common import LISTS, TABS, forget, keep, money, scope_name, slug, tab_now, today, writable

PLACES = {"overview": ("Overview", "home"), "holdings": ("Holdings", "account_balance_wallet"), "performance": ("Performance", "trending_up"),
          "transactions": ("Transactions", "receipt_long"), "reports": ("Reports", "description"), "update": ("Update", "sync"), "settings": ("Settings", "settings")}
#: The addresses of 3.3 and before, so that a link kept somewhere still leads to what it showed: the place, and the tab in it.
OLD = {"": ("overview", ""), "portfolio": ("overview", ""), "dashboard": ("overview", ""), "analytics": ("performance", "Risk"), "position": ("share", "Overview"),
       "import": ("update", "Trades"), "actions": ("update", "Corporate actions"), "tools": ("settings", "")}
#: The width up to which Streamlit lays the rail over the page.
_FOLDS = 768
_KINDS = ("family", "group", "entity", "strategy", "portfolio")


_ONCE = {"to-settle": "unresolved", "what-brought-it": "attribution"}          # what a tab was called in an address kept from before


def pages() -> dict[str, st.Page]:
    """Every address, new and old. A page here is an address only: what stands on it is drawn by its place."""
    return {k: st.Page(lambda: None, title=PLACES[place_of(k)][0], url_path=k, default=not k) for k in (*OLD, *PLACES)}


def place_of(url_path: str) -> str:
    place = OLD[url_path][0] if url_path in OLD else url_path
    return "holdings" if place == "share" else place


def may_update(desk: Desk) -> bool:
    return bool(desk.is_admin or writable(desk) or writable(desk, "import"))


# ── the address ──────────────────────────────────────────────────────────────────────────────────────────────────────
#: Where the days are chosen: the place, and the name its choices go by.
_DAYS = {"performance": "perf", "reports": "rep", "transactions": "reg"}


def _read_days(key: str, asked: dict[str, str]) -> None:
    s = st.session_state
    forget(f"{key}_period", f"{key}_from", f"{key}_to", f"{key}_on")
    if asked.get("period"):
        s[f"{key}_period"] = asked["period"]                    # ``period`` finds the name it stands for
    for k in ("from", "to", "on"):
        try:
            d = date.fromisoformat(asked.get(k, ""))
        except ValueError:
            continue
        if date(1950, 1, 1) <= d <= today():
            s[f"{key}_{k}"] = d


def _days(key: str, usual: str) -> dict[str, str]:
    """The chosen days, for the address, where they are not the usual ones."""
    s, pick = st.session_state, st.session_state.get(f"{key}_period")
    if pick is None or pick == usual:
        return {}
    own = {k: s[f"{key}_{k}"].isoformat() for k in ("from", "to") if s.get(f"{key}_{k}")} if pick == "Own dates" else {}
    return {"period": slug(pick), **own}


def _views(place: str) -> str:
    """Whose tabs are shown: the place's, or in Holdings those of the share that is open."""
    return "share" if place == "holdings" and st.session_state.get("holding") else place


def _read(place: str, asked: dict[str, str]) -> None:
    """Open what an address names. Whether this user may see it is checked where it is drawn."""
    s = st.session_state
    kind, _, number = asked.get("at", "").partition("-")
    if kind in _KINDS and number.isdigit():
        s["scope"] = (kind, int(number[:9]))
    if place == "holdings":
        share = asked.get("share", "")
        s["holding"] = int(share[:9]) if share.isdigit() else None
        if s["holding"] is None:            # a share's own address says nothing of the list behind it
            s["held_or_sold"] = next((x for x in LISTS if slug(x) == asked.get("show")), LISTS[0])
    if (views := _views(place)) in TABS:
        s[f"tab_{views}"] = next((t for t in TABS[views] if slug(t) == _ONCE.get(asked.get("tab"), asked.get("tab"))), TABS[views][0])
    if place == "reports":
        s["report"] = next((k for k in KINDS_OF if asked.get("report") in (slug(reports.shown(k)), slug(k))), None)
    if place in _DAYS and asked.get("tab") != "risk":
        _read_days(_DAYS[place], asked)
    if place == "performance":
        if asked.get("tab") == "risk":
            risk.read(asked)
        else:
            forget("perf_by")
            if by := next((b for b in BY if slug(b) == asked.get("by")), None):
                s["perf_by"] = by


def arrive(desk: Desk, url_path: str) -> str:
    """Settle which place this is and what is open in it, before anything is drawn."""
    s, place, asked = st.session_state, place_of(url_path), st.query_params.to_dict()
    sent = s.pop("_sent", False)
    if "_place" not in s:                   # the first page of a visit
        old, tab = OLD.get(url_path, ("", ""))
        _read(place, {**asked, "tab": slug(tab)} if tab else asked)
        if tab:
            s[f"tab_{old}"] = tab
        if url_path == "position":
            symbol = asked.get("symbol", "").upper()
            s["holding"] = next((k for k, a in desk.assets().items() if symbol and a["symbol"].upper() == symbol), None)
        s["_arrived"] = True
    elif place != s["_place"]:
        if not sent:
            # Every step the reader takes in the app goes through ``_go`` and is marked; what is not marked is Back or Forward.
            _read(place, s.get("_seen", {}).get(place) or asked)
        s["_arrived"] = True
    elif asked and asked != s.get("_address") and not (asked == s.get("_before") and time.monotonic() - s["_left"] < 0.8):
        # Back, within the place. The browser may also send the address of a moment ago, before it has taken the new one.
        _read(place, asked)
        s["_address"] = asked
    if place != s.get("_place"):
        _shut()
    s["_place"] = place
    return place


def leave(place: str, cookie: str) -> None:
    """Write what is open to the address, last thing on the page."""
    s = st.session_state
    now: dict[str, str] = {}
    if s.get("samhita_appearance") == "Paper":       # Slate is the default, and defaults are left out
        now["theme"] = "paper"
    if at := s.get("scope"):
        now["at"] = f"{at[0]}-{at[1]}"
    if place == "holdings" and s.get("holding"):
        now["share"] = str(s["holding"])
    elif place == "holdings" and (which := s.get("held_or_sold")) and which != LISTS[0]:
        now["show"] = slug(which)
    if (views := _views(place)) in TABS and (tab := tab_now(views)) != TABS[views][0]:
        now["tab"] = slug(tab)
    if views == "share" and "tab" not in now and s.get("tf_selected", "1Y") != "1Y":
        now["window"] = s["tf_selected"]
    if place == "performance":
        now |= risk.address() if tab == "Risk" else _days("perf", "All to date")
        if tab == "Attribution" and (by := s.get("perf_by")) and by != BY[0]:
            now["by"] = slug(by)
    if place == "reports" and (kind := s.get("report")):
        now["report"] = slug(reports.shown(kind))
        if KINDS_OF[kind] == "period":
            now |= _days("rep", "This financial year")
        elif KINDS_OF[kind] == "as on" and (on := s.get("rep_on")) and on != today():
            now["on"] = on.isoformat()
    if place == "transactions":
        now |= _days("reg", "Last 1 year")
    keep()
    was, arrived = s.get("_address") or {}, s.pop("_arrived", False)
    if not arrived and any(was.get(k) != now.get(k) for k in ("at", "share", "tab", "report", "show")):
        st.query_params.from_dict(now)      # a step of the reader's own: Back undoes it
    if was != now:
        s["_before"], s["_left"] = was, time.monotonic()
    s["_address"] = now
    s["_seen"] = {**s.get("_seen", {}), place: now}
    names = json.dumps([place, *(k for k in OLD if place_of(k) == place)])
    address = json.dumps("?" + urlencode(now) if now else "").replace("<", "\\u003c")
    unseen(f"""<script>(function(){{try{{
        var w = window.parent, l = w.location, cut = l.pathname.lastIndexOf('/') + 1;
        w.document.cookie = {cookie};
        if ({names}.indexOf(l.pathname.slice(cut)) < 0) return;
        var to = l.pathname.slice(0, cut) + '{place}';
        if (to !== l.pathname || l.search !== {address}) w.history.replaceState(w.history.state, '', to + {address} + l.hash);
    }}catch(e){{}}}})();</script>""")


def turn(page) -> None:
    """``st.switch_page``, less the step it adds to the browser's history: it first empties the address of the page being left,
    so Back would show that page twice. Should Streamlit change within, it is the plain switch."""
    ctx = get_script_run_ctx()
    send = getattr(ctx, "enqueue", None)
    if send is None:
        st.switch_page(page)

    def rest(msg) -> None:
        if not msg.HasField("page_info_changed"):
            send(msg)
    ctx.enqueue = rest
    try:
        st.switch_page(page)
    finally:
        del ctx.enqueue


# ── the rail ─────────────────────────────────────────────────────────────────────────────────────────────
def _shut() -> None:
    """Close the open menu. Streamlit leaves one open after a choice; it is a new menu, and closed, only when it stands elsewhere in the page."""
    st.session_state["_menu"] = st.session_state.get("_menu", 0) + 1


def _slot():
    """Where a menu stands: one level deeper every other time."""
    return st.container() if st.session_state.get("_menu", 0) % 2 else nullcontext()


def _open(place: str, here: bool) -> None:
    st.session_state["holding"] = st.session_state["report"] = None     # the whole list, also when pressed while a share or report is open
    if not here:
        st.session_state["_go"] = place
    _shut()


def _look(other: str) -> None:
    """Runs before the page does, so the press draws it once."""
    st.session_state["samhita_appearance"] = other
    _shut()


def _mine(desk: Desk) -> None:
    """One's own account: how it looks, the password, the way out."""
    s = st.session_state
    other = "Slate" if s.get("samhita_appearance") == "Paper" else "Paper"
    st.button(f"Switch to {other}", key="my_look", type="tertiary", width="stretch", on_click=_look, args=(other,))
    if st.button("Change password", key="my_password", type="tertiary", width="stretch"):
        s["_dialog"] = {"kind": "password"}
        _shut()
        st.rerun()
    if st.button("Sign out", key="my_out", type="tertiary", width="stretch"):
        gate.sign_out()
    if st.button("Sign out on every device", key="my_out_all", type="tertiary", width="stretch"):
        tools.sign_out_everywhere(desk)


#: A form that opens puts the cursor in its first field. Where that is a date, its calendar would open by itself and cover the form;
#: so a date takes the cursor only from the reader's own hand: a press on it, or the Tab key.
#: On a touch screen a button shows no hint for the mouse, which an iPhone may spend the first tap on; and the hint of a ? stays until the next tap,
#: where the browser took it away as it came.
#: A finger on a chart moves the page, as everywhere else: the chart took it for a zoom and held the page still. A tap shows the figures until the
#: next: taken for the start of a drag, it hid them as they came.
#: And a box for a figure brings up the figures' keys, not the letters'.
_CALM = """(function(){var at=null,tab=0,finger=false;
document.addEventListener('pointerdown',function(e){at=e.target;finger=e.pointerType==='touch'},true);
window.addEventListener('mouseover',function(e){if(finger&&e.target.closest&&e.target.closest('button'))e.stopImmediatePropagation()},true);
window.addEventListener('touchstart',function(e){if(e.target.closest&&e.target.closest('.js-plotly-plot .draglayer'))e.stopImmediatePropagation()},{capture:true,passive:true});
window.addEventListener('mousedown',function(e){if(finger&&e.target.closest&&e.target.closest('.js-plotly-plot .draglayer'))e.stopImmediatePropagation()},true);
var FIGURE=/^(Quantity|Price|Rupees|Amount|Brokerage|STT|GST|Stamp duty|Transaction charges|Tax deducted|Percentage|Shares received|New shares|How many|Cost (left|that stays)|When a company pays|for every|to$)/;
window.addEventListener('touchstart',function(e){var i=e.target;if(i.tagName!=='INPUT'||i.type!=='text')return;var n=i.getAttribute('aria-label')||'';
if(FIGURE.test(n)){if(i.inputMode!=='decimal')i.inputMode='decimal'}else if(/^(Your )?[Ee]mail/.test(n))i.autocapitalize='none'},{capture:true,passive:true});
var held=null,HINT='[data-testid="stTooltipHoverTarget"],.js-plotly-plot .nsewdrag';
document.addEventListener('pointerdown',function(e){var h=held;held=null;if(h&&!h.contains(e.target))h.dispatchEvent(new MouseEvent('mouseout',{bubbles:true,relatedTarget:document.body}))},true);
window.addEventListener('mouseout',function(e){var h=finger&&e.isTrusted&&e.target.closest&&e.target.closest(HINT);if(h&&at&&h.contains(at)){held=h;e.stopImmediatePropagation()}},true);
document.addEventListener('keydown',function(e){if(e.key==='Tab')tab=Date.now()},true);
window.addEventListener('focusin',function(e){var x=e.target,box=x.closest&&x.closest('[role="dialog"]');
if(!box)return;var first=x!==box&&!box.__met;box.__met=true;
var day=x.tagName==='INPUT'&&/^Select a date/.test(x.getAttribute('aria-label')||'');
if(!day&&!(first&&x.tagName==='BUTTON'))return;
var field=day?x.closest('[data-testid="stDateInput"]'):x;
if(Date.now()-tab<400||at&&field&&field.contains(at))return;
e.stopImmediatePropagation();if(!box.hasAttribute('tabindex'))box.setAttribute('tabindex','-1');box.style.outline='none';box.focus();},true);})();"""


def rail(desk: Desk, now: str) -> None:
    """The seven places. On a phone the rail is folded away behind the menu button, and folds again once a place is chosen."""
    update = may_update(desk)
    with st.sidebar:
        with st.container(key="rail"):
            for place, (name, icon) in PLACES.items():
                if place == "update" and not update:
                    continue
                if place == ("update" if update else "settings"):
                    st.markdown('<div class="rail-line"></div>', unsafe_allow_html=True)
                with st.container(key=f"rail-{place}{'-on' if place == now else ''}"):
                    # A button, not Streamlit's own link: that says nothing of itself, and could not be told from Back.
                    st.button(name, key=f"rail_{place}", icon=f":material/{icon}:", type="tertiary", width="stretch", on_click=_open, args=(place, place == now))
        with st.container(key="rail-me"):
            with _slot(), st.popover(desk.email.partition("@")[0], icon=":material/person:", width="stretch"):
                _mine(desk)
    fold()


def fold() -> None:
    """On a phone the rail closes once a choice in it was made, signing out too: it lies over the page."""
    unseen(f"""<script>/* sidebar-popover-guard {st.session_state.get("_menu", 0)} */(function(){{try{{
        var d = window.parent.document;
        window.parent.__ownHistory = true;      // each step within a place is one that Back undoes: the family's guard leaves them be
        if (!d.getElementById('samhita-calm')) {{ var s = d.createElement('script'); s.id = 'samhita-calm'; s.textContent = {json.dumps(_CALM)}; d.head.appendChild(s); }}
        d.querySelectorAll('[data-testid="stExpandSidebarButton"],[data-testid="stSidebarCollapseButton"] button').forEach(function(x){{
            x.setAttribute('aria-label', x.closest('[data-testid="stSidebar"]') ? 'Close the menu' : 'Menu')}});
        var bar = d.querySelector('[data-testid="stSidebar"]');
        if (window.parent.innerWidth <= {_FOLDS} && bar && bar.getAttribute('aria-expanded') === 'true')
            bar.querySelector('[data-testid="stSidebarCollapseButton"] button').click();
    }}catch(e){{}}}})();</script>""")


def rail_number(n: int) -> None:
    """What waits, beside Update. It is known only once the prices are read, after the rail has been drawn."""
    if n:
        st.markdown(f"<style>[class*='st-key-rail-update'] button::after {{ content: '{min(n, 999)}'; }}</style>", unsafe_allow_html=True)


# ── the header ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _choose(at: Scope) -> None:
    if at != st.session_state.get("scope"):
        st.session_state["scope"] = at
    _shut()


def _whose(desk: Desk, at: Scope, quotes: dict) -> None:
    """Family, groups, people, strategies and portfolios, each with what it is worth."""
    families = desk.families()
    for f in families:
        fid = f["id"]
        listed = [("", [(("family", fid), scope_name(desk, ("family", fid)), "")]),
                  ("Portfolios", [(("portfolio", p["id"]), p["name"], "locked" if p["locked"] else "not in the total" if p["aside"] else "") for p in desk.portfolios(fid)]),
                  ("Groups", [(("group", g["id"]), g["name"], "") for g in desk.groups(fid)]),
                  ("People", [(("entity", e["id"]), e["name"], "") for e in desk.entities(fid)]),
                  ("Strategies and goals", [(("strategy", x["id"]), x["name"], "") for x in desk.strategies(fid)])]
        for heading, rows in listed:
            if heading and rows:
                st.markdown(f'<div class="menu-head">{heading}</div>', unsafe_allow_html=True)
            for to, name, more in rows:
                value = sum((h.value for h in desk.holdings(to, quotes)), ZERO)
                with st.container(key=f"whose-{to[0]}-{to[1]}{'-on' if to == at else ''}"):
                    st.button(f"{plain(name)}{f' · {more}' if more else ''} :gray[₹{money(value, 0)}]", key=f"whose_{to[0]}_{to[1]}", on_click=_choose, args=(to,),
                              type="tertiary", width="stretch")


def plain(name: str) -> str:
    """A name as it is, where Streamlit would read marks in it as bold, a link or a colour."""
    return "".join(f"\\{c}" if c in r"\`*_{}[]()#+-.!|~$:<>" else c for c in name)


def _add(desk: Desk, at: Scope | None) -> None:
    """The one way in for something new. On a share's page the share is already filled in."""
    share = {"asset": a} if st.session_state.get("_place") == "holdings" and (a := st.session_state.get("holding")) else {}

    def ask(**what) -> None:
        st.session_state["_dialog"] = what
        _shut()
    if at and writable(desk) and at[0] != "strategy":
        for label, kind in (("Buy or sell", "trade"), ("Dividend", "add:DIVIDEND"), ("Bonus or split", "add:BONUS"), ("Something else", "add:")):
            st.button(label, key=f"add_{kind}", on_click=ask, kwargs={"kind": kind, **share}, type="tertiary", width="stretch")
    if desk.is_admin or writable(desk, "import"):
        def files() -> None:
            _shut()
            st.session_state["tab_update"] = "Trades"
            st.session_state["_go"] = "update"
        st.button("Import files", key="add_files", on_click=files, type="tertiary", width="stretch")


def initial(name: str) -> str:
    """The letter that stands for a portfolio in its mark; none for a name that begins with a sign."""
    first = name.strip()[:1].upper()
    return first if first.isalnum() else ""


def header(desk: Desk, at: Scope | None, place: str, quotes: dict, as_of: str, refresh: Callable[[], None]) -> None:
    """One band, the same on every page: whose and as of when, said as one thing; the prices again; and the way in for something new.
    What it is worth is not the frame's to say: that is Overview's answer."""
    whole = place == "settings" or place == "update"
    with st.container(key="head", horizontal=True, vertical_alignment="center", gap=None):
        if at:
            said = f" :gray[{as_of}]"
            st.markdown(f"<style>.stApp {{ --mark: '{'' if whole else initial(scope_name(desk, at))}'; }}</style>", unsafe_allow_html=True)
            with st.container(key=f"head-whose{'-all' if whole else ''}"), _slot():
                if whole:
                    st.button(f"All portfolios{said}", key="whose_all", disabled=True, help="This page is about every portfolio at once.")
                else:
                    with st.popover(plain(scope_name(desk, at)) + said):
                        _whose(desk, at, quotes)
            if st.button("Refresh prices", key="refresh", icon=":material/refresh:", type="tertiary", help="Read the prices again."):
                refresh()
        if (at and writable(desk) and at[0] != "strategy") or desk.is_admin or writable(desk, "import"):
            with st.container(key="head-add"), _slot(), st.popover("Add", icon=":material/add:", type="primary"):
                _add(desk, at)


def cookie_text(name: str, every: dict[str, str]) -> str:
    return json.dumps(f"{name}={quote(urlencode(every))}; path=/; max-age=31536000; SameSite=Lax")

