"""Step 15: Country Lens. Findex 2024 country data + IMF FAS -> k-means country clusters.

Reads
- dataset/Findex_Country_Level.xlsx  (sheet "Data", first row = series codes, second row = labels)
- dataset/Financial_Access_Survey.csv
- artifacts/green_matrix_country.parquet  (optional, Step 12 overlay)

Writes artifacts/country_clusters.parquet: one row per economy, aggregates only
(committed, `data_source` on every row).

Run:  python -m greenlend.countries          (Sub-Saharan Africa, the default)
      python -m greenlend.countries --all    (every economy in Findex 2024)

Countries with no Findex 2024 survey but in the Step 12 green matrix (today only
Rwanda, last surveyed 2017) are NOT used to build the clusters: they are placed in
the nearest cluster afterwards (`km.predict`, same scaling), marked
`cluster_fit_on = "assigned_from_older_data"`, and never counted as "where next".

Default scope is Sub-Saharan Africa: across all economies the mobile money
series is missing for 43% of countries (mostly high income), so the >= 30%
missing rule drops it and the "mobile-led" dimension disappears.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from greenlend.data_policy import check_table

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset"
ARTIFACTS = ROOT / "artifacts"
FINDEX_XLSX = DATASET / "Findex_Country_Level.xlsx"
FAS_CSV = DATASET / "Financial_Access_Survey.csv"
DATA_SOURCE = "findex_2024_country+imf_fas"

FINDEX_YEAR = 2024
FAS_MAX_YEAR = 2024
MAX_MISSING = 0.30           # drop a feature with >= 30% missing, median-impute the rest
K_RANGE = range(3, 6)        # k-means k = 3..5, chosen by silhouette
SEED = 42
FALLBACK_MIN_YEAR = 2017     # older Findex rows are too stale even to place a country
FIT_ON = "findex_2024"
ASSIGNED = "assigned_from_older_data"

# Findex series (codes from the "Series Table" sheet)
FINDEX_SERIES = {
    "account.t.d": "account_pct",            # Account (%, age 15+)
    "mobileaccount.t.d": "mobile_money_pct", # Mobile money account (%, age 15+)
}
# FAS: Total, per 100,000 adults. Series code = ISO3.<indicator>.<sector>...
FAS_SERIES = {
    "FA22.COMBANK": "branches_per_100k",     # Branches excl. HQ, commercial banks
    "FA18._Z": "atms_per_100k",              # ATMs
    "FA57._Z": "mm_agents_per_100k",         # Registered mobile money agent outlets
}
FEATURES = ["account_pct", "mobile_money_pct", "gender_gap_pts",
            "branches_per_100k", "atms_per_100k", "mm_agents_per_100k"]
# Skewed counts are log-transformed before scaling so a few countries don't dominate.
LOG_FEATURES = {"branches_per_100k", "atms_per_100k", "mm_agents_per_100k"}


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_findex(path: Path = FINDEX_XLSX, year: int = FINDEX_YEAR,
                fallback_for: set[str] | frozenset[str] = frozenset()) -> pd.DataFrame:
    """One row per economy: account %, mobile money %, gender gap (men - women, points).

    Economies surveyed in `year` use it. Economies in `fallback_for` with no `year`
    survey use their latest survey from FALLBACK_MIN_YEAR on (findex_year says which).
    """
    cols = ["countrynewwb", "codewb", "year", "regionwb24_hi", "incomegroupwb24",
            "group", "group2", *FINDEX_SERIES]
    df = pd.read_excel(path, sheet_name="Data", header=0, skiprows=[1], usecols=cols)
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    # economies only: aggregates have no region / income group
    df = df[df["regionwb24_hi"].notna() & df["incomegroupwb24"].notna() & (df["codewb"].str.len() == 3)]
    df = df[df["year"] <= year].rename(columns=FINDEX_SERIES)

    latest = df[df["group"] == "all"].groupby("codewb")["year"].max()
    use_year = latest[(latest == year) | (latest.index.isin(fallback_for) & (latest >= FALLBACK_MIN_YEAR))]
    df = df[df["codewb"].map(use_year) == df["year"]]

    allrows = df[df["group"] == "all"].set_index("codewb")
    gender = df[df["group"] == "gender"].pivot_table(index="codewb", columns="group2", values="account_pct")
    out = pd.DataFrame({
        "iso3": allrows.index,
        "country": allrows["countrynewwb"].values,
        "region": allrows["regionwb24_hi"].values,
        "income_group": allrows["incomegroupwb24"].values,
        "account_pct": allrows["account_pct"].astype(float).values * 100,
        "mobile_money_pct": allrows["mobile_money_pct"].astype(float).values * 100,
        "findex_year": allrows["year"].astype(int).values,
    })
    if {"men", "women"} <= set(gender.columns):
        gap = (gender["men"] - gender["women"]) * 100
        out["gender_gap_pts"] = out["iso3"].map(gap)
    else:
        out["gender_gap_pts"] = np.nan
    return out.reset_index(drop=True)


def load_fas(path: Path = FAS_CSV, max_year: int = FAS_MAX_YEAR) -> pd.DataFrame:
    """One row per ISO3: latest non-null value <= max_year for each FAS indicator, plus its year."""
    df = pd.read_csv(path, low_memory=False)
    df = df[(df["SEX"] == "Total") & (df["TYPE_OF_TRANSFORMATION"] == "Per 100,000 adults")]
    parts = df["SERIES_CODE"].str.split(".")
    df = df.assign(iso3=parts.str[0], key=parts.str[1] + "." + parts.str[2])
    df = df[df["key"].isin(FAS_SERIES)]
    years = [c for c in df.columns if c.isdigit() and int(c) <= max_year]

    out = []
    for (iso3, key), g in df.groupby(["iso3", "key"]):
        s = g[years].iloc[0].astype(float)
        s = s[s.notna()]
        if s.empty:
            continue
        out.append({"iso3": iso3, "feature": FAS_SERIES[key], "value": float(s.iloc[-1]), "year": int(s.index[-1])})
    long = pd.DataFrame(out)
    if long.empty:
        return pd.DataFrame(columns=["iso3", *FAS_SERIES.values()])
    wide = long.pivot(index="iso3", columns="feature", values="value")
    yrs = long.pivot(index="iso3", columns="feature", values="year").add_suffix("_year")
    return wide.join(yrs).reset_index()


# ---------------------------------------------------------------------------
# Features + clustering
# ---------------------------------------------------------------------------

def prepare(df: pd.DataFrame, features: list[str] = FEATURES, max_missing: float = MAX_MISSING):
    """Median-impute features with < max_missing missing, drop the rest, log + standardise.

    Returns (X standardised array, kept feature names, report dict). The scaling
    parameters are in report["_scaling"] so `transform` can place other countries
    on the same scale (it is removed before the report is written).
    """
    missing = df[features].isna().mean()
    kept = [f for f in features if missing[f] < max_missing]
    dropped = {f: round(float(missing[f]), 3) for f in features if f not in kept}
    x = df[kept].astype(float).copy()
    medians = x.median()
    x = x.fillna(medians)
    for f in kept:
        if f in LOG_FEATURES:
            x[f] = np.log1p(x[f].clip(lower=0))
    mu, sd = x.mean(), x.std(ddof=0).replace(0, 1)
    z = (x - mu) / sd
    report = {"kept": kept, "dropped_too_sparse": dropped,
              "missing_share": {f: round(float(missing[f]), 3) for f in features},
              "imputed_with_median": {f: round(float(medians[f]), 3) for f in kept if missing[f] > 0},
              "_scaling": {"medians": medians, "mu": mu, "sd": sd}}
    return z.to_numpy(), kept, report


def transform(df: pd.DataFrame, kept: list[str], scaling: dict) -> np.ndarray:
    """Apply the fitted imputation / log / scaling from `prepare` to other rows."""
    x = df[kept].astype(float).fillna(scaling["medians"])
    for f in kept:
        if f in LOG_FEATURES:
            x[f] = np.log1p(x[f].clip(lower=0))
    return ((x - scaling["mu"]) / scaling["sd"]).to_numpy()


def choose_k(X: np.ndarray, k_range=K_RANGE, seed: int = SEED, return_model: bool = False):
    """k-means for each k, pick the best silhouette. Returns (labels, k, scores[, model])."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    scores, fits = {}, {}
    for k in k_range:
        if k >= len(X):
            continue
        km = KMeans(n_clusters=k, n_init=20, random_state=seed).fit(X)
        scores[k] = float(silhouette_score(X, km.labels_))
        fits[k] = km
    if not scores:
        raise ValueError("too few countries to cluster")
    best = max(scores, key=scores.get)
    rounded = {k: round(v, 3) for k, v in scores.items()}
    if return_model:
        return fits[best].labels_, best, rounded, fits[best]
    return fits[best].labels_, best, rounded


def name_clusters(df: pd.DataFrame, labels: np.ndarray, kept: list[str]) -> dict[int, str]:
    """Plain-language name per cluster from its medians vs the medians of all countries.

    - inclusion: account % >= 80 high, >= 50 mid, else low
    - channel:   "mobile-led" = mobile money above the overall median AND bank
                 branches below it; otherwise "many branches" / "few branches"
                 when branches are 30% above / below the overall median
    - "wide gender gap" when the median gap is >= 10 points
    """
    med = df[kept].median()
    names = {}
    for c in sorted(set(labels)):
        g = df.loc[labels == c, kept].median()
        parts = []
        acc = g.get("account_pct")
        if acc is not None:
            parts.append("high inclusion" if acc >= 80 else "mid inclusion" if acc >= 50 else "low inclusion")
        mm, br = g.get("mobile_money_pct"), g.get("branches_per_100k")
        if mm is not None and br is not None and mm > med["mobile_money_pct"] and br < med["branches_per_100k"]:
            parts.append("mobile-led")
        elif br is not None:
            if br > med["branches_per_100k"] * 1.3:
                parts.append("many branches")
            elif br < med["branches_per_100k"] * 0.7:
                parts.append("few branches")
        gap = g.get("gender_gap_pts")
        if gap is not None and not np.isnan(gap) and gap >= 10:
            parts.append("wide gender gap")
        names[c] = ", ".join(parts).capitalize() or f"Cluster {c + 1}"
    seen: dict[str, int] = {}
    for c, n in names.items():
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[c] = f"{n} ({seen[n]})"
    return names


def describe(df: pd.DataFrame, labels: np.ndarray, kept: list[str], names: dict[int, str]) -> dict:
    """One-line description + medians per cluster."""
    out = {}
    for c, name in names.items():
        g = df.loc[labels == c]
        m = g[kept].median()
        bits = []
        if "account_pct" in m:
            bits.append(f"{m['account_pct']:.0f}% have an account")
        if "mobile_money_pct" in m and not np.isnan(m["mobile_money_pct"]):
            bits.append(f"{m['mobile_money_pct']:.0f}% mobile money")
        if "branches_per_100k" in m:
            bits.append(f"{m['branches_per_100k']:.0f} bank branches per 100k adults")
        if "gender_gap_pts" in m and not np.isnan(m["gender_gap_pts"]):
            bits.append(f"gender gap {m['gender_gap_pts']:.0f} pts")
        out[name] = {"n_countries": int(len(g)), "description": "Median country: " + ", ".join(bits) + ".",
                     "examples": g.sort_values("account_pct", ascending=False)["country"].head(5).tolist(),
                     "medians": {k: round(float(v), 2) for k, v in m.items()}}
    return out


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def build(findex: pd.DataFrame, fas: pd.DataFrame, green: pd.DataFrame | None = None,
          ssa_only: bool = False) -> tuple[pd.DataFrame, dict]:
    df = findex.merge(fas, on="iso3", how="left")
    if ssa_only:
        df = df[df["region"].str.startswith("Sub-Saharan")].reset_index(drop=True)
    if "findex_year" not in df:
        df["findex_year"] = FINDEX_YEAR
    fit = (df["findex_year"] == FINDEX_YEAR).to_numpy()

    # Clusters are built from the current survey only; older rows are placed afterwards.
    X, kept, prep = prepare(df[fit])
    scaling = prep.pop("_scaling")
    labels_fit, k, scores, km = choose_k(X, return_model=True)
    labels = np.empty(len(df), dtype=int)
    labels[fit] = labels_fit
    if (~fit).any():
        labels[~fit] = km.predict(transform(df[~fit], kept, scaling))
    names = name_clusters(df[fit].reset_index(drop=True), labels_fit, kept)
    df["cluster"] = labels
    df["cluster_name"] = df["cluster"].map(names)
    df["cluster_fit_on"] = np.where(fit, FIT_ON, ASSIGNED)
    df["is_mobile_led"] = df["cluster_name"].str.contains("mobile-led", case=False)

    # Step 12 overlay
    if green is not None and not green.empty:
        g = green[["iso3", "quadrant", "share_priority_firms"]].rename(
            columns={"quadrant": "green_quadrant", "share_priority_firms": "green_priority_share"})
        df = df.merge(g, on="iso3", how="left")
    else:
        df["green_quadrant"] = pd.NA
        df["green_priority_share"] = np.nan
    # Older-data countries are shown, never recommended.
    df["where_next"] = ((df["green_quadrant"] == "Priority for green lending") & df["is_mobile_led"]
                        & (df["cluster_fit_on"] == FIT_ON))
    df["data_source"] = DATA_SOURCE

    fitted = df[df["cluster_fit_on"] == FIT_ON].reset_index(drop=True)
    clusters = describe(fitted, fitted["cluster"].to_numpy(), kept, names)
    older = df[df["cluster_fit_on"] == ASSIGNED]
    for name in clusters:
        clusters[name]["assigned_from_older_data"] = older.loc[older["cluster_name"] == name, "country"].tolist()
    report = {
        "scope": "Sub-Saharan Africa" if ssa_only else "all economies in Findex 2024",
        "n_countries": int(len(df)),
        "n_countries_fit": int(fit.sum()),
        "k": int(k), "silhouette": scores,
        "features": prep,
        "clusters": clusters,
        "assigned_from_older_data": {r.country: int(r.findex_year) for r in older.itertuples()},
        "assigned_rule": (f"No Findex {FINDEX_YEAR} survey: placed in the nearest cluster using its latest "
                          f"survey (>= {FALLBACK_MIN_YEAR}), not used to build the clusters, never 'where next'"),
        "where_next": df.loc[df["where_next"], "country"].tolist(),
        "where_next_rule": "green quadrant 'Priority for green lending' (Step 12) AND a mobile-led cluster",
        "data_source": DATA_SOURCE,
    }
    return df, report


OUT_COLUMNS = ["iso3", "country", "region", "income_group", *FEATURES,
               "branches_per_100k_year", "atms_per_100k_year", "mm_agents_per_100k_year", "findex_year",
               "cluster", "cluster_name", "cluster_fit_on", "is_mobile_led", "green_quadrant", "green_priority_share",
               "where_next", "data_source"]


def run(dataset_dir: Path = DATASET, out_dir: Path = ARTIFACTS, ssa_only: bool = True,
        verbose: bool = True) -> tuple[pd.DataFrame, dict]:
    green_path = Path(out_dir) / "green_matrix_country.parquet"
    green = pd.read_parquet(green_path) if green_path.exists() else None
    # Only the green-matrix (ES) countries may fall back to an older Findex survey.
    fallback = frozenset(green["iso3"]) if green is not None else frozenset()
    findex = load_findex(Path(dataset_dir) / FINDEX_XLSX.name, fallback_for=fallback)
    fas = load_fas(Path(dataset_dir) / FAS_CSV.name)
    df, report = build(findex, fas, green, ssa_only)
    table = df[[c for c in OUT_COLUMNS if c in df.columns]]
    problems = check_table(table, "country_clusters")
    if problems:
        raise ValueError("; ".join(problems))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out_dir / "country_clusters.parquet", index=False)
    (out_dir / "country_clusters.json").write_text(json.dumps(report, indent=2) + "\n")
    _register(out_dir, ["country_clusters.parquet", "country_clusters.json"])
    if verbose:
        print(f"{report['n_countries']} countries, k = {report['k']} (silhouette {report['silhouette']})")
        print(f"Features kept: {report['features']['kept']}; dropped: {report['features']['dropped_too_sparse']}")
        for name, info in report["clusters"].items():
            print(f"- {name} ({info['n_countries']}): {info['description']} e.g. {', '.join(info['examples'][:3])}")
        if report["assigned_from_older_data"]:
            print("Placed from older Findex data (not used to fit):", report["assigned_from_older_data"])
        print("Where next:", report["where_next"] or "none")
    return table, report


def _register(out_dir: Path, names: list[str]) -> None:
    from greenlend.etl_es import _register as reg
    reg(out_dir, names)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true", help="cluster every economy, not only Sub-Saharan Africa")
    ap.add_argument("--dataset-dir", type=Path, default=DATASET)
    ap.add_argument("--out-dir", type=Path, default=ARTIFACTS)
    args = ap.parse_args()
    run(args.dataset_dir, args.out_dir, ssa_only=not args.all)


if __name__ == "__main__":
    main()
