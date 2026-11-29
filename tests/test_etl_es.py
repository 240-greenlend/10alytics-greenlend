"""Step 12 (B-1): Enterprise Surveys raw codes -> components. Runs without the real data."""

import importlib.util

import numpy as np
import pandas as pd
import pytest

from greenlend import etl_es, green
from greenlend.data_policy import check_table


def _round_2023():
    # k82: 1 loan, 2 line, 3 both, 4 no; k162: 1-3 applied, 4 no
    return pd.DataFrame({
        "idstd": [1, 2, 3, 4, 5], "wstrict": [1.0] * 5,
        "k30": [4, 0, -9, 2, 3], "k82": [4, 1, 4, -9, 4], "k162": [1, 4, 4, 4, 1],
        "k20a1": [3, np.nan, np.nan, np.nan, 1], "k17": [np.nan, 1, 3, -9, np.nan],
        "k3a": [100, 50, -9, 0, 80], "ge7": [1, 2, -9, 2, 1], "ge8d": [2, 2, 1, 2, 1],
        "n2b": [10, 50, -9, 30, 20], "d2": [1000, 1000, 1000, 1000, 0],   # annual cost, annual sales
    })


def _round_2025():
    # k82a loan / k82b line, k162a / k162b applied: 1 yes, 2 no
    return pd.DataFrame({
        "idstd": [1, 2, 3], "wstrict": [1.0] * 3,
        "k30": [1, 3, 4], "k82a": [2, 1, 2], "k82b": [2, 2, 2],
        "k162a": [2, 1, 2], "k162b": [2, 2, 2], "k20a1": [np.nan, 1, np.nan],
        "k17": [1, np.nan, 4], "k3a": [60, 20, 100], "ge7": [2, 1, 2], "ge8d": [1, 1, 2],
        "c32b": [1, 2, 4], "d2": [120, 120, 120],                         # MONTHLY cost, annual sales
    })


def test_components_2023_round():
    c = etl_es.to_components(_round_2023())
    assert list(c["fg_obstacle"].fillna(-1)) == [1.0, 0.0, -1, 0.5, 0.75]       # -9 -> NaN
    assert list(c["fg_no_credit"].fillna(-1)) == [1.0, 0.0, 1.0, -1, 1.0]
    assert list(c["fg_rejected"].fillna(-1)) == [1.0, 0.0, 1.0, -1, 0.0]        # rejected / no need / discouraged / DK / approved
    assert list(c["gs_monitor"].fillna(-1)) == [1.0, 0.0, -1, 0.0, 1.0]
    assert (c["data_source"] == "es_microdata").all()


def test_components_2025_round():
    c = etl_es.to_components(_round_2025())
    assert list(c["fg_no_credit"]) == [1.0, 0.0, 1.0]
    assert list(c["fg_rejected"]) == [0.0, 0.0, 1.0]
    assert list(c["gs_energy"]) == [1.0, 1.0, 0.0]


def test_components_within_range():
    for raw in (_round_2023(), _round_2025()):
        c = etl_es.to_components(raw)
        comps = c[list(green.FG_WEIGHTS) + list(green.ES_GS_WEIGHTS)]
        assert ((comps >= 0) & (comps <= 1) | comps.isna()).all().all()


@pytest.mark.skipif(importlib.util.find_spec("pyarrow") is None, reason="needs pyarrow")
def test_end_to_end_on_fake_dta(tmp_path):
    rng = np.random.default_rng(1)
    ds = tmp_path / "dataset"
    ds.mkdir()
    for country, year, make in (("Kenya", 2025, _round_2025), ("Ghana", 2023, _round_2023)):
        base = make()
        df = base.sample(60, replace=True, random_state=1).reset_index(drop=True)
        df["idstd"] = np.arange(len(df))
        df["wstrict"] = rng.uniform(1, 5, len(df))
        df["a4a"], df["a6a"] = 1, 1
        df.astype(float).to_stata(ds / f"es-{country}-{year}-full-data.dta", write_index=False)
    out = tmp_path / "artifacts"
    res = etl_es.run(ds, out, tmp_path / "processed" / "es_firms.parquet", verbose=False)
    table = pd.read_parquet(out / "green_matrix_country.parquet")
    assert check_table(table, "green_matrix_country") == []
    assert set(table["country"]) == {"Kenya", "Ghana"}
    assert (out / "green_checks.json").exists()
    assert 0 <= res["checks"]["y_share"] <= 1


def test_electricity_intensity_2023_annual_cost():
    c = etl_es.to_components(_round_2023())
    # ratios 0.01, 0.05, NaN (-9), 0.03, NaN (sales 0): lowest intensity -> greenest
    assert list(c["elec_cost_annual"].fillna(-1)) == [10, 50, -1, 30, 20]
    assert c["gs_elec"].isna().tolist() == [False, False, True, False, True]
    assert c.loc[0, "gs_elec"] > c.loc[3, "gs_elec"] > c.loc[1, "gs_elec"]


def test_electricity_intensity_2025_monthly_cost_times_12():
    c = etl_es.to_components(_round_2025())
    assert list(c["elec_cost_annual"]) == [12, 24, 48]
    assert c["gs_elec"].is_monotonic_decreasing          # more electricity per sale -> less green
    assert c["gs_elec"].between(0, 1).all()


def test_green_score_uses_three_items():
    assert list(green.ES_GS_WEIGHTS) == ["gs_monitor", "gs_energy", "gs_elec"]
    assert green.ES_GS_MIN_ITEMS == 2
