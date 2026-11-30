"""Home: where to start today. Quick score, the groups worth a campaign, your decisions."""

import streamlit as st

import api_client
import ui

TOP_N = 5


def quick_score() -> None:
    """Fill the Score form with the picked customer and score it there."""
    pick = st.session_state.get("home_pick")
    preset = st.session_state["presets"][pick]
    for field, value in preset["profile"].items():
        st.session_state[f"form_{field}"] = value
    st.session_state["preset_pick"] = pick
    st.session_state["form_ref"] = ""
    st.session_state["auto_score"] = True


def open_group(cohort: dict) -> None:
    """Open the Portfolio page filtered to this group."""
    st.session_state.update(f_country=cohort["country"], f_location=cohort["location_type"],
                            f_phone=cohort["cellphone_access"], f_job=cohort["job_type"])
    st.session_state["go_to"] = "app_pages/portfolio.py"


if "presets" not in st.session_state:
    st.session_state["presets"] = {p["id"]: p for p in api_client.call("presets")[0]}
presets = st.session_state["presets"]

rows, _ = api_client.call("cohorts", limit=500)
people = sum(r["n_unbanked"] for r in rows)
reachable = sum(r["share_look_bankable"] * r["n_unbanked"] for r in rows)
decisions = st.session_state.get("decisions", [])
count = {kind: sum(d["decision"] == kind for d in decisions) for kind in ("accept", "edit", "reject")}

# --- Numbers at a glance -------------------------------------------------------------
with st.container(horizontal=True):
    st.metric("Unbanked who look bankable", f"{reachable / people:.0%}" if people else "n/a",
              border=True, help="Share of unbanked people in the sample whose score clears "
                                "their country's bar.")
    st.metric("People who meet the bar", f"{reachable:,.0f}", border=True)
    st.metric("Your decisions today", len(decisions), border=True,
              help=f"Accepted {count['accept']}, edited {count['edit']}, rejected {count['reject']}. "
                   "Kept for this session.")

left, right = st.columns([2, 3], gap="large")

# --- Quick score ---------------------------------------------------------------------
with left:
    with st.container(border=True):
        st.subheader("Quick score", icon=":material/bolt:")
        st.selectbox("Sample customers", list(presets), index=None,
                     format_func=lambda i: ui.first_name(presets[i]), placeholder="Choose a customer",
                     key="home_pick")
        pick = st.session_state.get("home_pick")
        if pick:
            ui.customer_card(presets[pick])
        if st.button("Score", type="primary", icon=":material/query_stats:", key="home_score",
                     disabled=not pick, on_click=quick_score):
            st.switch_page("app_pages/score.py")
        st.page_link("app_pages/score.py", label="Or fill in the form", icon=":material/edit_note:")

# --- Top groups ----------------------------------------------------------------------
with right:
    with st.container(border=True):
        st.subheader("Top groups to approach", icon=":material/groups:")
        st.caption("Most people who meet the bar first. The bar is a typical account holder's score. Cohorts with fewer than 20 people are hidden.")
        if not rows:
            st.info("No groups found.", icon=":material/filter_alt_off:")
        for i, r in enumerate(rows[:TOP_N]):
            with st.container(horizontal=True, vertical_alignment="center", key=f"top_{i}"):
                st.markdown(f"**{r['country']}** · {r['job_type']}  \n"
                            f":gray[{r['share_look_bankable'] * r['n_unbanked']:,.0f} people meet the bar]  \n"
                            f":gray[{r['suggested_product']}]")
                st.badge(r["location_type"], color="gray")
                st.badge("Has phone" if r["cellphone_access"] == "Yes" else "No phone",
                         icon=":material/smartphone:", color="gray")
                st.space("stretch")
                st.button("Open", icon=":material/arrow_forward:", type="tertiary",
                          key=f"open_{i}", on_click=open_group, args=(r,))
        st.page_link("app_pages/portfolio.py", label="See all groups", icon=":material/list:")

if st.session_state.pop("go_to", None):
    st.switch_page("app_pages/portfolio.py")

# --- Recent decisions ----------------------------------------------------------------
if decisions:
    st.subheader("Your last decisions", icon=":material/history:")
    st.dataframe(decisions[-5:][::-1], hide_index=True, alt="Your five most recent decisions",
                 column_order=["time", "subject_id", "decision", "edited_text"])
