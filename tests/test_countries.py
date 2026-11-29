"""Step 15: Country Lens features, clustering and naming. Runs without the real data."""

import numpy as np
import pandas as pd

from greenlend import countries
from greenlend.data_policy import check_table


def _fake(n=40, seed=0):
    rng = np.random.default_rng(seed)
    groups = rng.integers(0, 3, n)
    acc = np.choose(groups, [rng.normal(85, 5, n), rng.normal(60, 5, n), rng.normal(35, 5, n)]).clip(0, 100)
    mm = np.choose(groups, [rng.normal(20, 5, n), rng.normal(55, 5, n), rng.normal(15, 5, n)]).clip(0, 100)
    br = np.choose(groups, [rng.normal(15, 2, n), rng.normal(3, 1, n), rng.normal(2, 1, n)]).clip(0.1)
    findex = pd.DataFrame({
        "iso3": [f"C{i:02d}" for i in range(n)], "country": [f"Country {i}" for i in range(n)],
        "region": "Sub-Saharan Africa (excluding high income)", "income_group": "Low income",
        "account_pct": acc, "mobile_money_pct": mm, "gender_gap_pts": rng.normal(8, 4, n), "findex_year": 2024,
    })
    findex.loc[3, "mobile_money_pct"] = np.nan                       # some gaps
    fas = pd.DataFrame({"iso3": findex["iso3"], "branches_per_100k": br,
                        "atms_per_100k": br * 2, "mm_agents_per_100k": mm * 30,
                        "branches_per_100k_year": 2024, "atms_per_100k_year": 2024, "mm_agents_per_100k_year": 2024})
    fas.loc[:30, "mm_agents_per_100k"] = np.nan                       # >30% missing -> dropped
    return findex, fas


def test_prepare_drops_sparse_and_imputes():
    findex, fas = _fake()
    df = findex.merge(fas, on="iso3")
    X, kept, rep = countries.prepare(df)
    assert "mm_agents_per_100k" not in kept and "mm_agents_per_100k" in rep["dropped_too_sparse"]
    assert "mobile_money_pct" in rep["imputed_with_median"]
    assert not np.isnan(X).any()
    assert np.allclose(X.mean(axis=0), 0, atol=1e-9)


def test_choose_k_in_range_and_deterministic():
    findex, fas = _fake()
    X, _, _ = countries.prepare(findex.merge(fas, on="iso3"))
    a = countries.choose_k(X)
    b = countries.choose_k(X)
    assert a[1] in countries.K_RANGE and a[1] == b[1]
    assert (a[0] == b[0]).all()


def test_build_names_mobile_led_and_where_next():
    findex, fas = _fake()
    green = pd.DataFrame({"iso3": findex["iso3"], "quadrant": "Priority for green lending",
                          "share_priority_firms": 0.3})
    df, rep = countries.build(findex, fas, green)
    assert df["cluster_name"].str.contains("Mobile-led|mobile-led").any()
    assert (df["where_next"] == (df["is_mobile_led"] & (df["green_quadrant"] == "Priority for green lending"))).all()
    assert set(rep["clusters"]) == set(df["cluster_name"])
    assert all(info["description"].startswith("Median country:") for info in rep["clusters"].values())
    table = df[[c for c in countries.OUT_COLUMNS if c in df.columns]]
    assert check_table(table, "country_clusters") == []


def test_build_without_green_overlay():
    findex, fas = _fake()
    df, rep = countries.build(findex, fas, None)
    assert not df["where_next"].any() and rep["where_next"] == []


def test_older_data_country_is_placed_but_does_not_change_the_clusters():
    findex, fas = _fake()
    base, rep0 = countries.build(findex, fas, None)
    old = findex.iloc[[0]].assign(iso3="OLD", country="Oldland", findex_year=2017)
    green = pd.DataFrame({"iso3": ["OLD"], "quadrant": ["Priority for green lending"], "share_priority_firms": [0.5]})
    df, rep = countries.build(pd.concat([findex, old], ignore_index=True),
                              pd.concat([fas, fas.iloc[[0]].assign(iso3="OLD")], ignore_index=True), green)
    fitted = df[df["cluster_fit_on"] == countries.FIT_ON]
    assert rep["silhouette"] == rep0["silhouette"] and rep["k"] == rep0["k"]
    assert (fitted["cluster"].to_numpy() == base["cluster"].to_numpy()).all()       # same 40 labels
    row = df[df["iso3"] == "OLD"].iloc[0]
    assert row["cluster_fit_on"] == countries.ASSIGNED and row["cluster_name"] in set(base["cluster_name"])
    assert not row["where_next"]                                                     # shown, never recommended
    assert rep["assigned_from_older_data"] == {"Oldland": 2017} and rep["n_countries_fit"] == 40
    table = df[[c for c in countries.OUT_COLUMNS if c in df.columns]]
    assert check_table(table, "country_clusters") == []


def test_transform_matches_prepare_on_the_fit_rows():
    findex, fas = _fake()
    df = findex.merge(fas, on="iso3")
    X, kept, rep = countries.prepare(df)
    assert np.allclose(countries.transform(df, kept, rep["_scaling"]), X)
