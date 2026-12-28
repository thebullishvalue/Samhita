"""Signing in. Until someone has, nothing of the record is read for the page."""

from __future__ import annotations

import hmac
import time

import streamlit as st
from streamlit.components.v1 import html as components_html

from core import access
from core.ledger import Desk, create_owner, has_owner, join
from core.store import Record, StoreError
from ui import usage
from ui.components import render_nav_brand
from views.common import REFUSALS, guard, record, settled, setup_code

_COOKIE = "samhita_stay"
_USER, _MARK, _KEEP, _DAYS, _SINCE, _LEFT = "_user_id", "_user_mark", "_stay_cookie", "_stay_days", "_stay_since", "_left"


def _write_cookie() -> None:
    """Keep or forget this browser. Only a page's script can write a cookie here; it stands on the page for a minute, as one
    that the next drawing took away at once was not always run, and the browser was then forgotten. ``whose``: written only over
    that user's own, so a tab left open neither undoes a sign-out in another nor puts its user in the place of who signed in since.
    ``longer``: only over one that ends no later, so a tab that was not asked to stay does not cut short one that was."""
    put = st.session_state.get(_KEEP) or {}
    keep, days, whose = put.get("token"), put.get("days", 0), put.get("whose")
    if keep is None or time.time() - put.get("since", 0) > 60:
        st.session_state.pop(_KEEP, None)
        st.empty()              # its place is kept: a page that moves by one stands there twice until it is drawn
        return
    # Not ticked: a cookie without an age, which goes when the browser is closed.
    age = "" if days == access.VISIT_DAYS else f" max-age={int(days * 86400)};"
    until = f"&&+c.split('.')[1]<={int(keep.split('.')[1])}" if put.get("longer") else ""
    only = f"if(document.cookie.split('; ').some(function(c){{return c.indexOf('{_COOKIE}={int(whose)}.')===0{until}}}))" if whose else ""
    components_html(f"<script>/* sidebar-popover-guard: lifted out of the layout */{only}document.cookie='{_COOKIE}={keep}; path=/;{age} "
                    "SameSite=Lax'+(parent.location.protocol==='https:'?'; Secure':'');</script>", height=0)


def _put(token: str, days: float, whose: int | None, longer: bool = False) -> None:
    st.session_state[_KEEP] = {"token": token, "days": days, "since": time.time(), "whose": whose, "longer": longer}


def _remember(rec: Record, user_id: int, days: float, whose: int | None, longer: bool = False) -> None:
    st.session_state[_DAYS], st.session_state[_SINCE] = days, time.time()
    _put(access.token(rec.con, user_id, days), days, whose, longer)


def _not_let_in(e: Exception, how: str) -> None:
    """To the log: that it was, and never by whom."""
    st.error(str(e))
    usage.event("sign-in", "failed" if isinstance(e, StoreError) else "refused", how, why=str(e) if isinstance(e, StoreError) else "what was entered")


def _enter(rec: Record, user_id: int, keep: bool) -> None:
    st.session_state[_USER], st.session_state[_MARK] = user_id, access.session_mark(rec.con, user_id)
    _remember(rec, user_id, access.STAY_DAYS if keep else access.VISIT_DAYS, None)
    st.session_state.pop(_LEFT, None)
    usage.event("sign-in", "ok", "form", days=access.STAY_DAYS if keep else access.VISIT_DAYS)
    st.rerun()


def stay(desk: Desk) -> None:
    """After one's own password has changed: this page goes on, every other must sign in again."""
    _remember(desk.record, desk.user_id, st.session_state.get(_DAYS, access.VISIT_DAYS), desk.user_id)
    st.session_state[_MARK] = access.session_mark(desk.record.con, desk.user_id)


def sign_out() -> None:
    who = st.session_state.get(_USER)
    kept = {k: v for k, v in st.session_state.items() if k in ("samhita_appearance", "_url_read") or k.startswith("_usage_")}
    st.session_state.clear()
    st.session_state.update(kept)
    st.session_state[_LEFT] = True
    _put("", 0, who)
    usage.event("sign-in", "reset", "signed out")
    st.rerun()


def desk() -> Desk | None:
    """The signed-in user's desk, or None once the page has asked them to sign in."""
    slot = st.empty()       # holds the form, always at one place: left empty for a signed-in user, or it stays in sight while the first page loads
    try:
        rec = record()
    except REFUSALS as e:
        usage.event("source", "failed", "the record", why=str(e), once=True, instead="nothing opened")
        with st.container(key="gate"):
            _mark()
            st.error(f"**The record could not be opened.** {e} Nothing is shown, so that nothing can be saved over it.")
            if st.button("Try again", key="retry-store", width="stretch"):
                st.rerun()
        return None
    user_id = st.session_state.get(_USER)
    if user_id is None and not st.session_state.get(_LEFT):
        kept = st.context.cookies.get(_COOKIE)
        user_id = access.user_of(rec.con, kept)
        if user_id is not None:
            left = access.days_left(kept)
            usage.event("sign-in", "ok", "this browser's cookie", once=True)
            st.session_state[_DAYS] = access.STAY_DAYS if left > access.VISIT_DAYS else access.VISIT_DAYS
            if left > access.VISIT_DAYS:        # written again, to the same day: Safari drops after a week what a script wrote
                _put(kept, left, user_id, longer=True)
        st.session_state[_MARK] = user_id and access.session_mark(rec.con, user_id)
    if user_id is not None and st.session_state.get(_MARK) != access.session_mark(rec.con, user_id):
        st.session_state.pop(_USER, None)       # the password was changed, or every sign-in ended, since this page was opened
        user_id = None
        usage.event("sign-in", "reset", "ended elsewhere")
    if user_id is not None:
        try:
            out = Desk(rec, user_id)
            st.session_state[_USER] = user_id
            if st.session_state.get(_DAYS) == access.VISIT_DAYS and time.time() - st.session_state.get(_SINCE, 0) > 1800:
                _remember(rec, user_id, access.VISIT_DAYS, user_id, longer=True)     # in use still
            _write_cookie()
            return out
        except access.AccessError:
            st.session_state.pop(_USER, None)
    _write_cookie()
    with slot.container():
        with st.container(key="gate"):
            _mark()
            if has_owner(rec):
                _sign_in(rec)
            else:
                _set_up(rec)
    return None


def _mark() -> None:
    """The app's name over the form. The rail has nothing to say to someone who is not in yet, so it is not there."""
    render_nav_brand()


def _sign_in(rec: Record) -> None:
    ways = ("Sign in", "First time here")
    first = settled("gate_mode", ways) == ways[1]
    st.segmented_control("Sign in", ways, key="gate_mode", label_visibility="collapsed")
    with st.form("join" if first else "signin", border=True):
        email = st.text_input("Email", autocomplete="username")
        if first:
            code = st.text_input("One-time code", help="Given to you by whoever added you. It works once, for seven days.",
                                 autocomplete="one-time-code")
            password = st.text_input("Choose a password", type="password", autocomplete="new-password",
                                     help=f"At least {access.MIN_PASSWORD} characters.")
            again = st.text_input("The same password again", type="password", autocomplete="new-password")
        else:
            password = st.text_input("Password", type="password", autocomplete="current-password")
        keep = st.checkbox(f"Stay signed in on this device for {access.STAY_DAYS} days",
                           help="Without it you stay signed in until the browser is closed, or for half a day without use.")
        if not st.form_submit_button("Join" if first else "Sign in", type="primary", width="stretch"):
            return
        try:
            if first and password != again:
                raise access.AccessError("The two passwords are not the same.")
            with st.spinner("Signing in"):
                user_id = join(rec, guard(), email, code, password) if first else access.sign_in(rec.con, guard(), email, password)
        except REFUSALS as e:
            _not_let_in(e, "join" if first else "password")
            return
    _enter(rec, user_id, keep)


def _set_up(rec: Record) -> None:
    with st.form("setup", border=True):
        st.markdown("**Set up Samhita.** You become its owner, and add everyone else.")
        code = st.text_input("Set-up code", type="password", help="The setup_code written in the app's secrets.")
        email = st.text_input("Your email", autocomplete="username")
        password = st.text_input("Choose a password", type="password", autocomplete="new-password",
                                 help=f"At least {access.MIN_PASSWORD} characters.")
        again = st.text_input("The same password again", type="password", autocomplete="new-password")
        if not st.form_submit_button("Set up", type="primary", width="stretch"):
            return
        try:
            guard().allow("setup")
            if len(setup_code()) < 8:
                raise access.AccessError("The app's secrets need a setup_code of at least 8 characters under [store].")
            if not hmac.compare_digest(code.strip().encode(), setup_code().encode()):
                guard().failed("setup")
                raise access.AccessError("The set-up code is not right.")
            if password != again:
                raise access.AccessError("The two passwords are not the same.")
            with st.spinner("Setting up"):
                user_id = create_owner(rec, email, password)
        except REFUSALS as e:
            _not_let_in(e, "set-up")
            return
    _enter(rec, user_id, False)
