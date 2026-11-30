"""Shared UI pieces: sign-in, header and navigation, footer, and the score card."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

import api_client

SCORE_HELP = ("Ranking score: higher means more like people who already have an account. "
              "It is not a probability.")
SEGMENTS = {
    "underserved_likely": ("Worth a conversation", ":material/thumb_up:", "green"),
    "low": ("Lower priority for now", ":material/schedule:", "gray"),
}
DATA_SOURCE = "Zindi Financial Inclusion in Africa"

NAV_CSS = Path(__file__).with_name("mobile_nav.css")


def officer() -> str:
    return st.session_state.get("officer", "")


def _sign_in() -> None:
    name = st.session_state.get("sign_in_name", "").strip()
    if name:
        st.session_state["officer"] = name
        st.query_params["officer"] = name


SIGN_OUT = ":material/logout: Sign out"


def sign_out() -> None:
    for key in ("officer", "sign_in_name", "decisions", "result", "history_loaded"):
        st.session_state.pop(key, None)
    st.query_params.pop("officer", None)


def _account_action() -> None:
    if st.session_state.get("account_menu") == SIGN_OUT:
        sign_out()


def sign_in_gate() -> None:
    """Ask for the officer's name; decisions are saved under it. The name is kept in
    the URL (?officer=), so a refresh keeps you signed in, and your saved decisions
    are loaded back from the API once per session."""
    from_url = str(st.query_params.get("officer", "")).strip()[:120]
    if not officer() and from_url:
        st.session_state["officer"] = from_url
    if officer():
        st.query_params["officer"] = officer()  # page links drop query params; put it back
        _load_history()
        return
    with st.container(horizontal_alignment="center"):
        with st.container(border=True, width=420):
            st.subheader("GreenLend", icon=":material/eco:")
            st.caption("Find people ready for a first bank product, see why, and decide.")
            with st.form("sign_in", border=False):
                st.text_input("Your name", key="sign_in_name", placeholder="e.g. Ramsey Okoth",
                              max_chars=120)
                st.form_submit_button("Continue", type="primary", icon=":material/login:",
                                      width="stretch", on_click=_sign_in, key="sign_in_btn")
    st.stop()


def _load_history() -> None:
    """Fill this session's decision list from the API once. Retried on later reruns
    while the API is asleep; decisions made meanwhile are kept and not duplicated."""
    if st.session_state.get("history_loaded"):
        return
    saved = api_client.decision_history(officer())
    if saved is None:
        return
    session = st.session_state.get("decisions", [])
    st.session_state["decisions"] = saved + [d for d in session if d not in saved]
    st.session_state["history_loaded"] = True


def api_badge() -> None:
    """Live mode of the last request, plus Retry while the API is down."""
    if not api_client.api_url():
        st.badge("Local mode", icon=":material/computer:", color="gray",
                 help="No API_URL is set, so scoring runs inside this app.")
        return
    mode = st.session_state.get("last_mode", api_client.current_mode())
    if mode == api_client.MODE_API and api_client.current_mode() == api_client.MODE_API:
        st.badge("Served by API", icon=":material/cloud_done:", color="green")
    else:
        st.badge("Local mode (API asleep)", icon=":material/cloud_off:", color="orange",
                 help="The API did not answer in time. It is waking up and will be used "
                      "again automatically. Scores are the same model.")
        st.button("Retry API", icon=":material/refresh:", type="tertiary",
                  on_click=api_client.retry_api, key="retry_api")


def header(pages: list[tuple[str, str, str]], active: str = "") -> None:
    """Brand, welcome, API mode and the ONE navigation: a row under the brand on wide
    screens, a fixed bottom bar on phones (mobile_nav.css). No sidebar."""
    # Mark the active link by its position, so the nav layout stays the same.
    n = next((i for i, (path, _, _) in enumerate(pages, 1) if path == active), 0)
    css = NAV_CSS.read_text().replace(".st-key-nav_active",
                                      f".st-key-app_nav > :nth-child({n})")
    st.html(f"<style>{css}</style>")
    with st.container(horizontal=True, vertical_alignment="center", key="app_header"):
        st.markdown("**:material/eco: GreenLend**")
        with st.container(horizontal=True, vertical_alignment="center", width="content"):
            with st.container(key="app_nav", horizontal=True, width="content"):
                for path, label, icon in pages:
                    st.page_link(path, label=label, icon=icon)
            # Account menu: stays top right on phones, where the page links move to the bottom bar.
            st.menu_button(officer(), [SIGN_OUT], icon=":material/account_circle:",
                           type="tertiary", key="account_menu", on_click=_account_action,
                           help="Your account")
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f"Welcome, **{officer()}**")
        st.space("stretch")
        api_badge()


def first_name(preset: dict[str, Any]) -> str:
    """Dropdown label: the person's first name only (the details sit in customer_card)."""
    return preset["name"].split(",")[0]


def customer_card(preset: dict[str, Any]) -> None:
    """One clear card for the picked sample customer: name, story, then labelled facts."""
    p = preset["profile"]
    with st.container(border=True, key="customer_card"):
        st.markdown(f"**:material/person: {first_name(preset)}**")
        st.write(preset["story"])
        with st.container(horizontal=True, gap="small"):
            st.badge(f"Age {p['age_of_respondent']}", icon=":material/cake:", color="gray")
            st.badge(p["job_type"], icon=":material/work:", color="gray")
            st.badge(p["country"], icon=":material/public:", color="gray")
            st.badge(p["location_type"], icon=":material/location_on:", color="gray")
            st.badge("Has phone" if p["cellphone_access"] == "Yes" else "No phone",
                     icon=":material/smartphone:", color="gray")


def health() -> dict[str, Any] | None:
    """/health once per mode per session, so the footer does not call the API on every rerun."""
    mode = api_client.current_mode()
    cached = st.session_state.get("health_cache")
    if cached and cached[0] == mode:
        return cached[1]
    try:
        data, served = api_client.call("health")
    except Exception:  # a missing artifact must not blank the page
        return None
    st.session_state["health_cache"] = (served, data)
    return data


def footer() -> None:
    """Provenance and mode on every page (PLAN §3.3 rules 4 and 8)."""
    st.space("large")
    h = health()
    if h is None:
        st.caption(":material/error: Model files are missing. Run `make train`.")
        return
    version = next(iter(h["model_versions"].values()))
    served = ("Served by API" if st.session_state.get("last_mode") == api_client.MODE_API
              else "Local mode (API asleep)" if api_client.api_url() else "Local mode")
    parts = [served, f"model `{version}`", f"data: {DATA_SOURCE}"]
    if h.get("stubs"):
        parts.append(f":orange[preview: {', '.join(h['stubs'])}]")
    st.caption(" · ".join(parts))
    st.container(key="page_end")  # room under the content for the phone bar


def score_and_bar(score: float, bar: float) -> tuple[str, str]:
    """Both on the 0-100 scale. One decimal only when they would round to the same
    number, so "68 / 100" never sits next to "Bar: 68 / 100" and "Lower priority".
    Same rule as the template text (greenlend.explain.build_text)."""
    fmt = ".1f" if round(score * 100) == round(bar * 100) else ".0f"
    return f"{score * 100:{fmt}}", f"{bar * 100:{fmt}}"


def score_card(result: dict[str, Any], country: str) -> None:
    """Score out of 100 (never %), segment, product, reasons and summary text."""
    label, icon, color = SEGMENTS.get(result["segment"], SEGMENTS["low"])
    score, bar = score_and_bar(result["inclusion_score"], result["bankable_bar"])
    with st.container(border=True):
        left, right = st.columns([1, 2], gap="large")
        with left:
            st.metric("Inclusion score", f"{score} / 100", help=SCORE_HELP)
            st.caption("Ranking score: higher = more like current account holders. "
                       "Not a probability.")
            st.badge(label, icon=icon, color=color)
            st.caption(f"Bar for {country}: {bar} / 100")
        with right:
            st.markdown("**Suggested product**")
            st.markdown(f":material/redeem: {result.get('suggested_product', 'n/a')}")
            st.caption("Based on the main job; edit if the person has other income.")
            if result.get("text"):
                st.markdown("**Why**")
                st.write(result["text"])
                tag = "AI-written" if result.get("source") == "llm" else "Template"
                st.caption(f":material/description: {tag}")
        up, down = st.columns(2, gap="large")
        with up:
            st.markdown("**Pushes the score up**")
            for r in result.get("positives", []):
                st.markdown(f":green[:material/arrow_upward:] {r['phrase']}  \n"
                            f":gray[{r['feature']} = {r['value']}]")
        with down:
            st.markdown("**Holds it back**")
            for r in result.get("negatives", []):
                st.markdown(f":red[:material/arrow_downward:] {r['phrase']}  \n"
                            f":gray[{r['feature']} = {r['value']}]")
