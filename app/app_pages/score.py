"""Score a profile: pick or enter a person, see score + reasons, then Accept / Edit / Reject."""

import re
import secrets

import pandas as pd
import streamlit as st

import api_client
import ui
from greenlend import schemas

LABELS = {
    "country": "Country",
    "location_type": "Location",
    "cellphone_access": "Mobile phone",
    "job_type": "Job",
    "education_level": "Education",
    "relationship_with_head": "Relationship to head of household",
    "marital_status": "Marital status",
    "age_of_respondent": "Age",
    "household_size": "Household size",
}
DEFAULTS = {**{f: v[0] for f, v in schemas.CATEGORIES.items()},
            "age_of_respondent": 35, "household_size": 4}


def k(field: str) -> str:
    return f"form_{field}"


for field, value in DEFAULTS.items():
    st.session_state.setdefault(k(field), value)

if "presets" not in st.session_state:
    st.session_state["presets"] = {p["id"]: p for p in api_client.call("presets")[0]}
presets = st.session_state["presets"]


def apply_preset() -> None:
    pick = st.session_state.get("preset_pick")
    if not pick:
        return
    for field, value in presets[pick]["profile"].items():
        st.session_state[k(field)] = value
    st.session_state["form_ref"] = ""
    st.session_state.pop("result", None)


# A customer reference such as KE-0042: letters, digits and dashes, with at least one
# digit, so a name can't be typed by mistake. Saved as subject_id "custom-<ref>".
REF_PATTERN = re.compile(r"^(?=.*\d)[A-Za-z0-9][A-Za-z0-9-]{0,39}$")


COUNTRY_CODES = {"Kenya": "KE", "Rwanda": "RW", "Tanzania": "TZ", "Uganda": "UG"}


def new_reference(country: str) -> str:
    """A fresh reference such as KE-482913, for a custom profile with none typed in."""
    return f"{COUNTRY_CODES.get(country, 'XX')}-{secrets.randbelow(10**6):06d}"


def subject_id(p: dict, pick: str | None, ref: str) -> str:
    """Preset id for an unchanged sample; otherwise custom-<reference>, generated
    when the officer typed none, so every custom person can be told apart."""
    if pick and presets[pick]["profile"] == p:
        return pick
    return f"custom-{ref or new_reference(p['country'])}"


def profile() -> dict:
    return {f: st.session_state[k(f)] for f in schemas.MODEL_FEATURES}


# --- Pick a person ---------------------------------------------------------------
st.caption("Score anyone: fill in the form below, or start from a sample. "
           "Gender is never used.")
st.selectbox("Start from a sample (optional)", list(presets), index=None,
             format_func=lambda i: ui.first_name(presets[i]), placeholder="Choose a customer",
             key="preset_pick", on_change=apply_preset,
             help="Invented profiles for trying the app. Not people from the dataset.")
if st.session_state.get("preset_pick"):
    ui.customer_card(presets[st.session_state['preset_pick']])

st.subheader("Profile to score", icon=":material/edit_note:")
st.caption("Change any field to score a new person. The person is not saved. "
           "Only your decision is.")
with st.form("profile", border=True):
    a, b, c = st.columns(3)
    a.selectbox(LABELS["country"], schemas.COUNTRIES, key=k("country"))
    b.segmented_control(LABELS["location_type"], schemas.LOCATION, required=True,
                        key=k("location_type"), width="stretch")
    c.segmented_control(LABELS["cellphone_access"], schemas.YES_NO, required=True,
                        key=k("cellphone_access"), width="stretch")
    a, b, c = st.columns(3)
    a.selectbox(LABELS["job_type"], schemas.JOB, key=k("job_type"))
    b.selectbox(LABELS["education_level"], schemas.EDUCATION, key=k("education_level"))
    c.selectbox(LABELS["marital_status"], schemas.MARITAL, key=k("marital_status"))
    a, b, c = st.columns(3)
    a.selectbox(LABELS["relationship_with_head"], schemas.RELATIONSHIP, key=k("relationship_with_head"))
    lo, hi = schemas.AGE_RANGE
    b.number_input(LABELS["age_of_respondent"], lo, hi, step=1, key=k("age_of_respondent"))
    lo, hi = schemas.HOUSEHOLD_RANGE
    c.number_input(LABELS["household_size"], lo, hi, step=1, key=k("household_size"))
    st.text_input("Customer reference (optional)", key="form_ref", max_chars=40,
                  placeholder="e.g. KE-0042",
                  help="Your own ID for this person, so you can find the decision later. "
                       "Leave it empty and one is made for you. Letters, digits and "
                       "dashes, with at least one digit. Never a name.")
    submitted = st.form_submit_button("Score this person", type="primary",
                                      icon=":material/query_stats:", key="score_btn")

if st.session_state.pop("auto_score", False):  # sent here by Quick score on Home
    submitted = True

if submitted:
    p = profile()
    ref = st.session_state.get("form_ref", "").strip()
    st.session_state["editing"] = False
    st.session_state.pop("decided", None)  # new score, new decision allowed
    if ref and not REF_PATTERN.match(ref):
        st.session_state.pop("result", None)
        st.error("Customer reference: use letters, digits and dashes, with at least one "
                 "digit (e.g. KE-0042). Never a name.", icon=":material/error:")
    else:
        st.session_state["subject_id"] = subject_id(p, st.session_state.get("preset_pick"), ref)
        try:
            st.session_state["result"] = api_client.call("explain", **p)[0]
            st.session_state["result_country"] = p["country"]
        except api_client.InputError as exc:
            st.session_state.pop("result", None)
            st.error(f"Please check the form: {exc}", icon=":material/error:")


# --- Result and decision --------------------------------------------------------
def save(kind: str, edited_text: str | None = None) -> None:
    result = st.session_state["result"]
    where = api_client.save_decision({
        "subject_id": st.session_state.get("subject_id", "custom"),
        "decision": kind,
        "edited_text": edited_text,
        "officer": ui.officer() or None,
        "model_version": result["model_version"],
    })
    st.session_state["decided"] = kind  # one decision per score
    st.session_state["toast"] = (f"Saved: {kind}"
                                 + ("" if where == "api" else " (kept in this session)"))


def close_editor() -> None:
    st.session_state["editing"] = False


@st.dialog("Edit the explanation", icon=":material/edit:", on_dismiss=close_editor)
def edit_dialog() -> None:
    st.text_area("Explanation", value=st.session_state["result"].get("text", ""),
                 height=180, key="edited_text")
    if st.button("Save edit", type="primary", key="save_edit"):
        save("edit", st.session_state["edited_text"])
        close_editor()
        st.rerun()


result = st.session_state.get("result")
if result:
    st.subheader("Result", icon=":material/insights:")
    sid = st.session_state.get("subject_id", "")
    if sid.startswith("custom-"):
        st.badge(f"Reference {sid.removeprefix('custom-')}", icon=":material/tag:",
                 color="blue", help="Saved with your decision. Note it to find this person later.")
    ui.score_card(result, st.session_state.get("result_country", ""))
    done = st.session_state.get("decided")
    with st.container(horizontal=True):
        st.button("Accept", type="primary", icon=":material/check:", key="accept",
                  on_click=save, args=("accept",), disabled=bool(done))
        st.button("Edit", icon=":material/edit:", key="edit", disabled=bool(done),
                  on_click=lambda: st.session_state.update(editing=True))
        st.button("Reject", icon=":material/close:", key="reject", on_click=save,
                  args=("reject",), disabled=bool(done))
    if done:
        st.caption(f"Decision saved: {done}. Score again to decide on another person.")
        if sid.startswith("custom-"):
            st.caption(f"Saved as {sid.removeprefix('custom-')}. "
                       "GreenLend stores references, not names.")
    else:
        st.caption("Product is based on the main job; use Edit if the person has other income.")
    if st.session_state.get("editing"):
        edit_dialog()

if "toast" in st.session_state:
    st.toast(st.session_state.pop("toast"), icon=":material/check_circle:")

decisions = st.session_state.get("decisions", [])
if decisions:
    with st.expander(f"Your decisions this session ({len(decisions)})", icon=":material/history:"):
        df = pd.DataFrame(decisions)
        st.dataframe(df, hide_index=True, alt="Decisions made in this session")
        st.download_button("Download as CSV", df.to_csv(index=False),
                           "decisions.csv", "text/csv", icon=":material/download:",
                           key="download_decisions")
