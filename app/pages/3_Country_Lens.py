"""Step 15: Country Lens. Where should green lending go next?

Reads committed artifacts only (works on Streamlit Cloud without the API):
- artifacts/country_clusters.parquet + country_clusters.json   (python -m greenlend.countries)
- artifacts/green_matrix_country.parquet + green_checks.json   (python -m greenlend.etl_es)
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from components.green_matrix import render_green_matrix

ART = Path(__file__).resolve().parents[2] / "artifacts"

st.set_page_config(page_title="Country Lens · GreenLend", page_icon="🌍", layout="wide")


@st.cache_data
def load():
    clusters = pd.read_parquet(ART / "country_clusters.parquet")
    report = json.loads((ART / "country_clusters.json").read_text())
    return clusters, report


try:
    clusters, report = load()
except FileNotFoundError:
    st.error("Country Lens data is missing. Run `python -m greenlend.countries` (and `make green` first).")
    st.stop()

st.title("🌍 Country Lens")
st.caption("Which markets look ready for green lending, and how do people there reach financial services?")

where_next = clusters.loc[clusters["where_next"].fillna(False), "country"].tolist()
c1, c2, c3 = st.columns(3)
c1.metric("Countries compared", report["n_countries"])
c2.metric("Market types (clusters)", report["k"])
c3.metric("Where next", ", ".join(where_next) if where_next else "None yet")

tab_map, tab_green = st.tabs(["Market types map", "Green lending 2×2"])

# ---------------------------------------------------------------------------
with tab_map:
    fig = px.choropleth(
        clusters, locations="iso3", color="cluster_name", hover_name="country",
        hover_data={"iso3": False, "account_pct": ":.0f", "mobile_money_pct": ":.0f",
                    "branches_per_100k": ":.1f", "gender_gap_pts": ":.0f"},
        labels={"cluster_name": "Market type", "account_pct": "Account %",
                "mobile_money_pct": "Mobile money %", "branches_per_100k": "Branches / 100k",
                "gender_gap_pts": "Gender gap (pts)"},
        scope="africa" if report["scope"].startswith("Sub-Saharan") else "world",
    )
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.05))
    st.plotly_chart(fig, width="stretch")

    st.subheader("What each market type means")
    for name, info in report["clusters"].items():
        extra = info.get("assigned_from_older_data") or []
        also = f" Also placed here from older data: {', '.join(extra)}." if extra else ""
        st.markdown(f"**{name}** ({info['n_countries']} countries): {info['description']} "
                    f"_e.g. {', '.join(info['examples'][:4])}_{also}")

    st.subheader("Country detail")
    pick = st.selectbox("Choose a country", sorted(clusters["country"]),
                        index=sorted(clusters["country"]).index("Kenya") if "Kenya" in set(clusters["country"]) else 0)
    row = clusters[clusters["country"] == pick].iloc[0]
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Have an account", f"{row['account_pct']:.0f}%")
    d2.metric("Mobile money", f"{row['mobile_money_pct']:.0f}%" if pd.notna(row["mobile_money_pct"]) else "n/a")
    d3.metric("Bank branches / 100k", f"{row['branches_per_100k']:.1f}" if pd.notna(row["branches_per_100k"]) else "n/a")
    d4.metric("Gender gap", f"{row['gender_gap_pts']:.0f} pts" if pd.notna(row["gender_gap_pts"]) else "n/a")
    st.write(f"Market type: **{row['cluster_name']}**")
    older = row.get("cluster_fit_on") == "assigned_from_older_data"
    if older:
        st.info(f"{pick} has no Findex 2024 survey. "
                f"These figures are from Findex {int(row['findex_year'])}, so {pick} was placed in the "
                "nearest market type afterwards. It was not used to build the market types and is never "
                "suggested as 'where next'.", icon=":material/history:")
    if pd.notna(row.get("green_quadrant")):
        st.write(f"Green lending quadrant (Enterprise Surveys): **{row['green_quadrant']}**")
    st.caption(f"Source: Global Findex {int(row['findex_year'])} (account, mobile money, gender gap) and "
               "IMF Financial Access Survey (latest year ≤ 2024). Gaps were filled with the median. "
               "data_source: " + str(row["data_source"]))

# ---------------------------------------------------------------------------
with tab_green:
    render_green_matrix(ART, show_table=False, key="lens")

st.divider()
st.markdown(f"**Where next?** {report['where_next_rule'].capitalize()}: "
            f"**{', '.join(where_next) if where_next else 'no country meets both yet'}**.")
