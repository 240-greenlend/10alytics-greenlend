"""Priority portfolio: groups of unbanked people for outreach campaigns, never individuals."""

import pandas as pd
import streamlit as st

import api_client
import ui
from greenlend import schemas

st.caption("Groups of unbanked people who look ready for a first product. "
           "Pick a row to see a typical person and why.")

with st.container(horizontal=True, vertical_alignment="bottom"):
    country = st.selectbox("Country", ["All"] + schemas.COUNTRIES, key="f_country")
    location = st.segmented_control("Location", schemas.LOCATION, key="f_location")
    phone = st.segmented_control("Mobile phone", schemas.YES_NO, key="f_phone")
    job = st.selectbox("Job", ["All"] + schemas.JOB, key="f_job")

rows, _ = api_client.call(
    "cohorts",
    country=None if country == "All" else country,
    location=location, phone=phone,
    job=None if job == "All" else job,
    limit=500,
)

if not rows:
    st.info("No groups match these filters. Cohorts with fewer than 20 people are hidden.",
            icon=":material/filter_alt_off:")
    st.stop()

df = pd.DataFrame(rows)
if (df["data_source"] == "stub_example").any():
    st.warning("Preview: these rows are invented examples, not real data.", icon=":material/construction:")

people = int(df["n_unbanked"].sum())
reachable = float((df["share_look_bankable"] * df["n_unbanked"]).sum())
st.subheader(f"{reachable / people:.0%} of the unbanked in this sample look bankable")
with st.container(horizontal=True):
    st.metric("People who look ready", f"{reachable:,.0f}", border=True,
              help="Unbanked people whose score clears their country's bar.")
    st.metric("Unbanked people covered", f"{people:,}", border=True)
    st.metric("Groups", f"{len(df)}", border=True)

table = df.assign(avg_score=(df["avg_score"] * 100).round())[
    ["country", "location_type", "cellphone_access", "job_type",
     "n_unbanked", "share_look_bankable", "avg_score", "suggested_product"]]
event = st.dataframe(
    table,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="cohort_table",
    alt="Priority groups, most reachable people first",
    column_config={
        "country": "Country",
        "location_type": "Location",
        "cellphone_access": "Phone",
        "job_type": "Job",
        "n_unbanked": st.column_config.NumberColumn("Unbanked", format="%d"),
        "share_look_bankable": st.column_config.ProgressColumn(
            "Look bankable", min_value=0, max_value=1, format="percent"),
        "avg_score": st.column_config.NumberColumn("Avg score", format="%d",
                                                   help="Out of 100. A ranking score, not a probability."),
        "suggested_product": "Suggested product",
    },
)
st.caption("Sorted by estimated reachable people. Cohorts with fewer than 20 people are "
           f"hidden. Source: {ui.DATA_SOURCE}.")

selected = event.selection.rows
if selected:
    cohort = rows[selected[0]]
    st.subheader("Typical person in this group", icon=":material/person:")
    st.caption("Built from the group's most common values. Not a real person.")
    try:
        result, _ = api_client.call("explain", **cohort["representative_profile"])
        ui.score_card(result, cohort["country"])
    except api_client.InputError as exc:
        st.error(f"Could not explain this group: {exc}", icon=":material/error:")

fair = st.expander("Fairness check", icon=":material/balance:", on_change="rerun", key="fair")
if fair.open:
    with fair:
        fairness = api_client.load_metrics().get("fairness_at_bankable_bar", {})
        records = [
            {"Split by": dim, "Group": group, "People": g["n"], "Flagged": g["flag_rate"],
             "Recall": g["recall"], "Precision": g["precision"],
             "Unbanked who look bankable": g["x_pct_unbanked_look_bankable"]}
            for dim, block in fairness.items() if isinstance(block, dict) and "groups" in block
            for group, g in block["groups"].items()
        ]
        if records:
            pct = st.column_config.NumberColumn(format="percent")
            st.dataframe(pd.DataFrame(records), hide_index=True, alt="Fairness by group",
                         column_config={c: pct for c in ["Flagged", "Recall", "Precision",
                                                         "Unbanked who look bankable"]})
            st.caption("Computed at the bankable bar. Gender is audited here, never used to score.")
            flagged = [d for d, b in fairness.items() if isinstance(b, dict) and b.get("flagged")]
            if flagged:
                st.caption(f":orange[Gaps flagged for review: {', '.join(flagged)}]")
        else:
            st.caption("No fairness table found in metrics.json.")

# Per-person list: only on a laptop that ran `make train`. The file is gitignored and
# never deployed (PLAN §3.3), so the public app shows groups only.
plist_path = api_client.artifact_dir() / "priority_list.parquet"
if plist_path.exists():
    plist = st.expander("People to contact (local run only)", icon=":material/list:",
                        on_change="rerun", key="plist")
    if plist.open:
        with plist:
            people_df = pd.read_parquet(plist_path)
            people_df = people_df[people_df["bank_account"] == 0].drop(
                columns=["bank_account", "gender_of_respondent"], errors="ignore")
            if country != "All":
                people_df = people_df[people_df["country"] == country]
            if location:
                people_df = people_df[people_df["location_type"] == location]
            people_df = people_df.sort_values("inclusion_score", ascending=False)
            st.dataframe(
                people_df.assign(inclusion_score=(people_df["inclusion_score"] * 100).round()),
                hide_index=True, alt="Unbanked people ranked by inclusion score",
                column_config={
                    "inclusion_score": st.column_config.NumberColumn("Score", format="%d"),
                    "explanation_text": "Why",
                },
            )
            st.caption("Out-of-fold scores. Never deployed: the file is gitignored.")
