"""Step 14: data shaping for the green matrix and fairness views."""

import json
from pathlib import Path

import pandas as pd

from greenlend import green, green_view as gv

ART = Path(__file__).resolve().parents[1] / "artifacts"


def _table():
    return pd.DataFrame({
        "country": ["Tanzania", "Kenya", "Ghana"], "iso3": ["TZA", "KEN", "GHA"], "survey_year": [2023, 2025, 2023],
        "n_firms": [576, 1021, 681], "finance_gap": [0.66, 0.50, 0.54], "green_score": [0.36, 0.22, 0.13],
        "quadrant": [green.PRIORITY, green.MONITOR, green.CONDITIONS],
        "share_priority_firms": [0.40, 0.11, 0.07], "share_conditions_firms": [0.2, 0.3, 0.4],
        "share_partners_firms": [0.1, 0.2, 0.1], "share_monitor_firms": [0.3, 0.39, 0.43],
        "data_source": "es_microdata",
    })


def test_headline_and_missing():
    assert gv.headline(None) is None
    text = gv.headline({"y_share": 0.173, "countries": {"A": {}, "B": {}}})
    assert text.startswith("17% of firms across 2 African countries")


def test_chart_frame_and_share_table():
    df = gv.chart_frame(_table())
    assert df.loc[0, "country"] == "Tanzania" and df.loc[0, "label"] == "Tanzania (40%)"
    shares = gv.firm_share_table(_table())
    assert list(shares.columns[:2]) == ["Country", "Firms surveyed"]
    assert shares.loc[0, green.PRIORITY] == 40.0
    assert set(gv.QUADRANT_CORNERS) == set(green.QUADRANTS) == set(gv.QUADRANT_COLORS)


def test_fairness_rows_from_real_metrics():
    metrics = json.loads((ART / "metrics.json").read_text())
    rows = gv.fairness_rows(metrics)
    assert {"Gender", "Location"} <= set(rows["Dimension"])
    assert rows["Recall %"].between(0, 100).all()
    assert rows.groupby("Dimension")["Recall gap (pts)"].nunique().eq(1).all()


def test_load_green_handles_missing(tmp_path):
    assert gv.load_green(tmp_path) == (None, None)


CHECKS = {"y_share": 0.2322,
          "countries": {"Tanzania": {"survey_year": 2023, "n_firms": 579, "y_share": 0.4514},
                        "Kenya": {"survey_year": 2025, "n_firms": 1024, "y_share": 0.1728}},
          "green_items_used": ["ge7 monitors CO2 emissions", "ge8d adopted energy-management measures",
                               "electricity cost / sales (n2b in 2023, c32b x 12 in 2025; d2 sales)"]}


def test_green_items_text_follows_the_artifact():
    assert gv.green_items_text(CHECKS) == ("Green score uses 3 survey items (monitors CO2, "
                                           "energy-saving measures, electricity use per sale).")
    assert gv.green_items_text(None) == ""


def test_green_items_text_matches_the_committed_checks():
    _, checks = gv.load_green(ART)
    if checks is None:
        import pytest
        pytest.skip("green_checks.json missing")
    assert f"uses {len(green.ES_GS_WEIGHTS)} survey items" in gv.green_items_text(checks)


def test_country_headline_and_options():
    assert gv.country_options(CHECKS) == ["Tanzania", "Kenya"]
    assert gv.country_headline(CHECKS, "Kenya") == ("17% of Kenya's firms are a priority for green lending "
                                                    "(1,024 firms surveyed, 2025).")
    assert gv.country_headline(CHECKS, "Peru") is None and gv.country_headline(None, "Kenya") is None


def test_share_long_for_the_stacked_bar():
    long = gv.share_long(_table())
    assert len(long) == 3 * 4 and set(long["Quadrant"]) == set(green.QUADRANTS)
    assert long.groupby("Country", observed=True)["Share of firms %"].sum().round(1).eq(100.0).all()
    assert list(long["Country"].cat.categories) == ["Tanzania", "Kenya", "Ghana"]
