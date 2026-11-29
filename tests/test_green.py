"""Step 12: green.py (Finance Gap, Green Score, quadrants, checks). Runs without any data."""

import numpy as np
import pandas as pd
import pytest

from greenlend import green
from greenlend.data_policy import check_table


def _firms(n=300, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "country": rng.choice(["Kenya", "Ghana", "Nigeria"], n),
        "sector": rng.choice(["Manufacturing", "Retail"], n),
        "fg_obstacle": rng.integers(0, 5, n) / 4,
        "fg_no_credit": rng.integers(0, 2, n).astype(float),
        "fg_rejected": rng.integers(0, 2, n).astype(float),
        "fg_self_fin": rng.uniform(0, 1, n),
        "gs_climate": rng.integers(0, 2, n).astype(float),
        "gs_target": rng.choice([0, 0.5, 1], n),
        "gs_monitor": rng.integers(0, 2, n).astype(float),
        "gs_energy": rng.integers(0, 5, n) / 4,
        "elec_cost": rng.uniform(1, 100, n),
        "sales": rng.uniform(1000, 10000, n),
        "wt": rng.uniform(0.5, 3, n),
        "data_source": "synthetic_sample",
    })
    df["gs_elec"] = green.elec_component(df, "elec_cost", "sales")
    return df


def test_weights_sum_to_one():
    assert sum(green.FG_WEIGHTS.values()) == pytest.approx(1)
    assert sum(green.GS_WEIGHTS.values()) == pytest.approx(1)


def test_weighted_score_rescales_missing_and_enforces_min_items():
    df = pd.DataFrame({"fg_obstacle": [1.0, 1.0, 1.0], "fg_no_credit": [0.0, np.nan, np.nan],
                       "fg_rejected": [0.0, 0.0, np.nan], "fg_self_fin": [0.0, 0.0, np.nan]})
    score, n = green.weighted_score(df, green.FG_WEIGHTS, green.FG_MIN_ITEMS)
    assert score[0] == pytest.approx(0.35)
    assert score[1] == pytest.approx(0.35 / 0.75)          # no_credit missing -> weights rescaled
    assert np.isnan(score[2]) and n[2] == 1                 # only 1 of 4 items -> NA


def test_out_of_range_component_rejected():
    with pytest.raises(ValueError):
        green.weighted_score(pd.DataFrame({"fg_obstacle": [4.0]}), green.FG_WEIGHTS, 1)


def test_quadrants_and_y_share():
    df = pd.DataFrame({
        "fg_obstacle": [1, 1, 0, 0.], "fg_no_credit": [1, 1, 0, 0.], "fg_rejected": [1, 1, 0, 0.],
        "gs_climate": [1, 0, 1, 0.], "gs_monitor": [1, 0, 1, 0.], "gs_energy": [1, 0, 1, 0.],
        "data_source": "es_aggregates",
    })
    res = green.compute(df, "country")
    assert list(res.table["quadrant"]) == [green.PRIORITY, green.CONDITIONS, green.PARTNERS, green.MONITOR]
    assert res.y_share == pytest.approx(0.25)
    assert res.n_dropped == 0


def test_weighted_median():
    assert green.weighted_median(pd.Series([1, 2, 3.])) == 2
    assert green.weighted_median(pd.Series([1, 2, 3.]), pd.Series([10, 1, 1.])) == 1


def test_elec_component_inverted_within_group():
    df = pd.DataFrame({"country": ["K"] * 3, "sector": ["M"] * 3,
                       "c": [1.0, 2.0, 3.0], "s": [100.0, 100.0, 0.0]})
    e = green.elec_component(df, "c", "s")
    assert e[0] > e[1] and np.isnan(e[2])                   # lower intensity -> greener; sales 0 -> NaN


def test_firm_level_end_to_end_and_checks():
    df = _firms()
    res = green.compute(df, "firm", weight_col="wt")
    assert set(res.table["quadrant"].dropna()) <= set(green.QUADRANTS)
    assert 0 < res.y_share < 1
    checks = green.run_checks(df, "firm", weight_col="wt")
    assert len(checks["sensitivity"]["runs"]) == 2 * (len(green.FG_WEIGHTS) + len(green.GS_WEIGHTS))
    assert set(checks["pc1_green"]["loadings"]) <= set(green.GS_WEIGHTS)
    assert 0 <= checks["y_share_equal_weights"] <= 1


def test_firm_summary_is_safe_to_commit():
    df = _firms()
    summ = green.firm_summary(green.compute(df, "firm", weight_col="wt"), weight_col="wt")
    assert check_table(summ, "firm_summary") == []
    assert (summ["n_firms"] >= green.MIN_FIRMS_PER_CELL).all()
    shares = summ.filter(like="share_").sum(axis=1)
    assert np.allclose(shares, 1)


def test_country_pipeline_from_published_pct():
    raw = pd.DataFrame({
        "country": ["A", "B", "C", "D"],
        "pct_finance_major_constraint": [40, 10, 30, 5],
        "pct_with_credit_line": [10, 50, 20, 60],
        "pct_wc_internal": [80, 50, 70, 40],
        "pct_climate_measures": [30, 20, 10, 40],
        "pct_monitor_co2": [10, 5, 2, 20],
        "pct_energy_mgmt": [25, 15, 5, 30],
        "data_source": "es_aggregates",
    })
    comp = green.components_from_country_pct(raw)
    assert comp.loc[0, "fg_no_credit"] == pytest.approx(0.9)
    mat = green.country_matrix(green.compute(comp, "country"))
    assert check_table(mat, "green_matrix_country") == []
    assert len(mat) == 4 and mat["quadrant"].notna().all()


def test_strict_median_with_coarse_green_scores():
    # most firms have no green practice -> median 0 -> "high green" = at least one practice
    gs = pd.Series([0, 0, 0, 0.5, 1.0])
    fg = pd.Series([0.9, 0.1, 0.8, 0.95, 0.2])   # median 0.8
    q, _, gs_med = green.assign_quadrant(fg, gs)
    assert gs_med == 0
    assert list(q) == [green.CONDITIONS, green.MONITOR, green.MONITOR, green.PRIORITY, green.PARTNERS]


def test_es_reduced_green_config():
    df = _firms()
    cfg = {"gs_weights": green.ES_GS_WEIGHTS, "gs_min_items": green.ES_GS_MIN_ITEMS}
    checks = green.run_checks(df, "firm", weight_col="wt", **cfg)
    assert set(checks["weights"]["green_score"]) == {"gs_monitor", "gs_energy", "gs_elec"}
    assert sum(green.ES_GS_WEIGHTS.values()) == pytest.approx(1.0)
    green_runs = [r for r in checks["sensitivity"]["runs"] if r["axis"] == "green_score"]
    assert len(green_runs) == 6
