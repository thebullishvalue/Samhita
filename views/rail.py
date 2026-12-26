"""The left rail: which family, and which of its portfolios, groups or people."""

from __future__ import annotations

import streamlit as st

from core.ledger import Desk
from views.common import scope, scope_family


def render(desk: Desk) -> None:
    families = desk.families()
    if not families:
        return
    at = scope(desk)
    family = scope_family(desk, at)
    st.markdown('<div class="sidebar-title">Family</div>', unsafe_allow_html=True)
    names = {f["id"]: f["name"] for f in families}
    if len(families) > 1:
        chosen = st.selectbox("Family", list(names), format_func=names.get, index=list(names).index(family), label_visibility="collapsed",
                              key=f"rail_family_{family}")
        if chosen != family:
            st.session_state["scope"] = ("family", chosen)
            st.rerun()
    options: dict[tuple, str] = {("family", family): "All portfolios" if len(families) > 1 else names[family]}
    options |= {("group", g["id"]): f"{g['name']} · group" for g in desk.groups(family)}
    options |= {("entity", e["id"]): f"{e['name']} · person" for e in desk.entities(family)}
    options |= {("portfolio", p["id"]): p["name"] + (" · locked" if p["locked"] else "") + (" · set aside" if p["aside"] else "")
                for p in desk.portfolios(family)}
    keys = list(options)
    if at not in keys:
        at = keys[0]
    pick = st.radio("Portfolio", keys, format_func=options.get, index=keys.index(at), label_visibility="collapsed",
                    key=f"rail_scope_{family}_{at[0]}_{at[1]}_{len(keys)}")
    if pick != at:
        st.session_state["scope"] = pick
        st.session_state.pop("holding", None)
        st.rerun()
