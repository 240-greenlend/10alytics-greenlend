"""Step 14: green matrix + fairness table components for the Streamlit UI.

Ramsey calls these from page 2 (Priority Portfolio):

    from components.green_matrix import render_green_matrix, render_fairness_table
    render_green_matrix()
    with st.expander("Fairness check"):
        render_fairness_table()

Both read committed artifacts only, so they work in local mode (API asleep).
Every chart shows its data_source underneath.
"""

from __future__ import annotations

import json
from pathlib import Path

import plotly.express as px
import streamlit as st

from greenlend import green_view as gv

ART = Path(__file__).resolve().parents[2] / "artifacts"


@st.cache_data
def _green(art: str):
    return gv.load_green(Path(art))


@st.cache_data
def _metrics(art: str):
    p = Path(art) / "metrics.json"
    return json.loads(p.read_text()) if p.exists() else None


def render_green_matrix(art: Path = ART, show_table: bool = True, key: str = "green",
                        default_country: str = "Kenya") -> None:
    """Per-country Y% headline (country selector) + Finance gap x Green 2x2 (one dot per
    country, the chosen one outlined) + stacked share of firms per quadrant."""
    table, checks = _green(str(art))
    if table is None or table.empty:
        st.info("Green matrix not built yet. Run `make green`.")
        return

    options = gv.country_options(checks) or sorted(table["country"])
    pick = st.selectbox("Country", options, key=f"{key}_country",
                        index=options.index(default_country) if default_country in options else 0)
    per = gv.country_headline(checks, pick)
    if per:
        st.metric(f"{pick}: firms that are a priority for green lending",
                  f"{checks['countries'][pick]['y_share']:.0%}", help=checks.get("y_definition", ""))
        st.markdown(f"**{per}**")
    pooled = gv.headline(checks)
    if pooled:
        st.caption(pooled)

    df = gv.chart_frame(table)
    xm, ym = gv.axis_splits(df)
    x_lo, x_hi = 0.0, max(df["green_score"].max() * 1.25, xm * 1.5, 0.1)
    y_lo, y_hi = min(df["finance_gap"].min() * 0.9, ym * 0.9), max(df["finance_gap"].max() * 1.08, ym * 1.1)

    fig = px.scatter(
        df, x="green_score", y="finance_gap", size="n_firms", color="quadrant", text="label",
        color_discrete_map=gv.QUADRANT_COLORS,
        hover_name="country",
        hover_data={"label": False, "n_firms": True, "priority_pct": True, "quadrant": False},
        labels={"green_score": "Green practice score (0–1, higher = greener)",
                "finance_gap": "Finance gap (0–1, higher = harder to get credit)",
                "n_firms": "Firms surveyed", "priority_pct": "% of firms in priority", "quadrant": "Quadrant"},
        size_max=40,
    )
    # Outline the chosen country so the selector and the chart agree.
    fig.for_each_trace(lambda t: t.update(marker_line_width=[3 if c == pick else 0 for c in t.hovertext],
                                          marker_line_color="#111111"))
    fig.add_vline(x=xm, line_dash="dash", line_color="grey")
    fig.add_hline(y=ym, line_dash="dash", line_color="grey")
    fig.add_shape(type="rect", x0=xm, x1=x_hi, y0=ym, y1=y_hi,
                  fillcolor=gv.QUADRANT_COLORS[gv.PRIORITY], opacity=0.08, line_width=0, layer="below")
    for name, (h, v) in gv.QUADRANT_CORNERS.items():
        fig.add_annotation(x=x_hi if h == "right" else x_lo, y=y_hi if v == "top" else y_lo,
                           text=name, showarrow=False, font=dict(size=11, color=gv.QUADRANT_COLORS[name]),
                           xanchor="right" if h == "right" else "left",
                           yanchor="top" if v == "top" else "bottom")
    fig.update_traces(textposition="top center")
    fig.update_xaxes(range=[x_lo, x_hi])
    fig.update_yaxes(range=[y_lo, y_hi])
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), showlegend=False, height=460)
    st.plotly_chart(fig, width="stretch", key=f"{key}_matrix")
    source = f"data_source: {', '.join(sorted(set(df['data_source'])))} (World Bank Enterprise Surveys)"
    st.caption("Each dot is a country; dot size = firms surveyed; label = share of its firms in the "
               "priority quadrant. Top right (shaded) = many credit-constrained firms that already use "
               f"green practices: where to launch green lending first. {gv.green_items_text(checks)} "
               + source)

    if show_table:
        bars = px.bar(gv.share_long(table), x="Share of firms %", y="Country", color="Quadrant",
                      orientation="h", color_discrete_map=gv.QUADRANT_COLORS,
                      category_orders={"Quadrant": list(gv.QUADRANT_COLORS)})
        bars.update_layout(barmode="stack", height=60 + 44 * len(table), margin=dict(l=0, r=0, t=10, b=0),
                           legend=dict(orientation="h", y=-0.25, title=None), xaxis_range=[0, 100])
        bars.update_yaxes(autorange="reversed", title=None)
        st.plotly_chart(bars, width="stretch", key=f"{key}_shares")
        st.caption("Share of each country's firms (survey-weighted, %) in each quadrant. " + source)


def render_fairness_table(art: Path = ART) -> None:
    """Fairness at the bankable bar (from metrics.json), with gaps over 10 points highlighted."""
    metrics = _metrics(str(art))
    if not metrics:
        st.info("metrics.json not found. Run `make train`.")
        return
    rows = gv.fairness_rows(metrics)
    if rows.empty:
        st.info("No fairness numbers in metrics.json.")
        return
    flagged = rows.loc[rows["Gap > 10 pts"], "Dimension"].unique().tolist()
    if flagged:
        st.warning("Recall gap above 10 points for: " + ", ".join(flagged)
                   + ". The model finds fewer likely-bankable people in these groups; "
                     "loan officers should review them by hand, not rely on the ranking alone.")
    st.dataframe(rows.drop(columns=["Gap > 10 pts"]), hide_index=True, width="stretch")
    st.caption("Computed on the hold-out set at the bankable bar. Recall = share of account holders the "
               "model flags. Gender is used only for this audit, never as a model input. "
               "data_source: zindi_financial_inclusion_africa")
