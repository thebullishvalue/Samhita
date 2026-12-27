"""Signing in. Until someone has, nothing of the record is read for the page."""

from __future__ import annotations

import hmac

import streamlit as st
from streamlit.components.v1 import html as components_html

from core import access
from core.ledger import Desk, create_owner, has_owner, join
from core.store import Record
from ui.components import render_empty_state, render_top_bar
from views.common import REFUSALS, guard, record, setup_code

_COOKIE = "samhita_stay"
_USER, _MARK, _KEEP, _LEFT = "_user_id", "_user_mark", "_stay_token", "_left"


def _write_cookie() -> None:
    """Keep or forget this browser, as was asked. Only a page's script can write a cookie here."""
    keep = st.session_state.pop(_KEEP, None)
    if keep is None:
        st.empty()              # its place is kept: a page that moves by one stands there twice until it is drawn
        return
    age = access.STAY_DAYS * 86400 if keep else 0
    components_html(f"<script>/* sidebar-popover-guard: lifted out of the layout */document.cookie='{_COOKIE}={keep}; path=/; max-age={age}; "
                    "SameSite=Lax'+(parent.location.protocol==='https:'?'; Secure':'');</script>", height=0)


def _enter(rec: Record, user_id: int, keep: bool) -> None:
    st.session_state[_USER], st.session_state[_MARK] = user_id, access.session_mark(rec.con, user_id)
    st.session_state[_KEEP] = access.token(rec.con, user_id) if keep else ""
    st.session_state.pop(_LEFT, None)
    st.rerun()


def stay(desk: Desk) -> None:
    """After one's own password has changed: this page goes on, every other must sign in again."""
    st.session_state[_MARK] = access.session_mark(desk.record.con, desk.user_id)


def sign_out() -> None:
    kept = {k: v for k, v in st.session_state.items() if k in ("samhita_appearance", "_url_read")}
    st.session_state.clear()
    st.session_state.update(kept)
    st.session_state[_LEFT], st.session_state[_KEEP] = True, ""
    st.rerun()


def desk() -> Desk | None:
    """The signed-in user's desk, or None once the page has asked them to sign in."""
    slot = st.empty()       # holds the form, always at one place: left empty for a signed-in user, or it stays in sight while the first page loads
    try:
        rec = record()
    except REFUSALS as e:
        render_top_bar(eyebrow="Samhita", target="PRIVATE LEDGER", status_label="NOT OPEN", status_tone="danger")
        render_empty_state("The record could not be opened", f"{e} Nothing is shown, so that nothing can be saved over it.",
                           eyebrow="Private store")
        if st.button("Try again", key="retry-store"):
            st.rerun()
        return None
    user_id = st.session_state.get(_USER)
    if user_id is None and not st.session_state.get(_LEFT):
        user_id = access.user_of(rec.con, st.context.cookies.get(_COOKIE))
        st.session_state[_MARK] = user_id and access.session_mark(rec.con, user_id)
    if user_id is not None and st.session_state.get(_MARK) != access.session_mark(rec.con, user_id):
        st.session_state.pop(_USER, None)       # the password was changed, or every sign-in ended, since this page was opened
        user_id = None
    if user_id is not None:
        try:
            out = Desk(rec, user_id)
            st.session_state[_USER] = user_id
            _write_cookie()
            return out
        except access.AccessError:
            st.session_state.pop(_USER, None)
    _write_cookie()
    with slot.container():
        render_top_bar(eyebrow="Samhita", target="PRIVATE LEDGER", status_label="SIGN IN", status_tone="neutral")
        with st.columns([1, 2, 1])[1]:
            if has_owner(rec):
                _sign_in(rec)
            else:
                _set_up(rec)
    return None


def _sign_in(rec: Record) -> None:
    first = st.segmented_control("Sign in", ["Sign in", "First time here"], default="Sign in", label_visibility="collapsed",
                                 key="gate_mode") == "First time here"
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
        keep = st.checkbox(f"Stay signed in on this device for {access.STAY_DAYS} days")
        if not st.form_submit_button("Join" if first else "Sign in", type="primary", width="stretch"):
            return
        try:
            if first and password != again:
                raise access.AccessError("The two passwords are not the same.")
            with st.spinner("Signing in"):
                user_id = join(rec, guard(), email, code, password) if first else access.sign_in(rec.con, guard(), email, password)
        except REFUSALS as e:
            st.error(str(e))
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
            st.error(str(e))
            return
    _enter(rec, user_id, False)
