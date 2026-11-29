"""Step 12 (B-1): Enterprise Surveys microdata -> Finance Gap x Green matrix.

Reads every `dataset/es-<Country>-<year>-full-data.dta`, maps the raw answers
to 0-1 components, runs green.py at firm level and writes:

- data/processed/es_firms.parquet        firm-level, LOCAL ONLY (gitignored)
- artifacts/green_matrix_country.parquet one row per country, committed
- artifacts/green_checks.json            Y%, PCA, +/-20% sensitivity, committed

Run:  python -m greenlend.etl_es            (Africa only, the default)
      python -m greenlend.etl_es --all      (also non-African rounds, e.g. Philippines)

Variable codes were checked in the 2023 (Ghana, Rwanda, Tanzania, Philippines)
and 2025 (Kenya, Uganda) files. The rounds differ:
- credit:    2023 `k82` (1 loan, 2 line, 3 both, 4 no)   | 2025 `k82a` loan + `k82b` line (1 yes, 2 no)
- applied:   2023 `k162` (1-3 yes, 4 no)                 | 2025 `k162a` + `k162b` (1 yes, 2 no)
- electricity: 2023 `n2b` annual cost                   | 2025 `c32b` monthly cost (x 12)
- same in both: `d2` annual sales, `k30` obstacle 0-4, `k17` reason for not applying (1 = no need),
  `k20a1` outcome (1/2 approved, 3 rejected, 4 withdrawn, -6 in process),
  `k3a` % working capital internal, `ge7` monitors CO2, `ge8d` energy measures (1 yes, 2 no),
  `wstrict` weight, `a4a` sector, `a6a` size.
Negative codes (-9 don't know, -7 does not apply, -6 in process) become NaN.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from greenlend import green
from greenlend.data_policy import check_table

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset"
PROCESSED = ROOT / "data" / "processed" / "es_firms.parquet"
ARTIFACTS = ROOT / "artifacts"
DATA_SOURCE = "es_microdata"
WEIGHT = "weight"   # wstrict, rescaled per country (see load_all)

ISO3 = {"Kenya": "KEN", "Uganda": "UGA", "Tanzania": "TZA", "Rwanda": "RWA",
        "Ghana": "GHA", "Nigeria": "NGA", "South Africa": "ZAF", "Philippines": "PHL"}
AFRICA = {"Kenya", "Uganda", "Tanzania", "Rwanda", "Ghana", "Nigeria", "South Africa"}
FILE_RE = re.compile(r"es-(?P<country>.+)-(?P<year>\d{4})-full-data\.dta$")

KEEP_RAW = ["idstd", "wstrict", "a4a", "a6a", "k30", "k82", "k82a", "k82b", "k162", "k162a", "k162b",
            "k17", "k20a1", "k3a", "ge7", "ge8d", "n2b", "c32b", "d2"]


def _clean(s: pd.Series) -> pd.Series:
    """Raw ES code -> float, negative special codes -> NaN."""
    s = pd.to_numeric(s, errors="coerce").astype(float)
    return s.where(s >= 0)


def _yes(s: pd.Series) -> pd.Series:
    """1 yes / 2 no -> 1.0 / 0.0, anything else NaN."""
    s = _clean(s)
    return s.map({1.0: 1.0, 2.0: 0.0})


def read_survey(path: Path) -> pd.DataFrame:
    """One ES .dta file -> raw columns we need + country, year, sector/size labels."""
    m = FILE_RE.search(path.name)
    if not m:
        raise ValueError(f"unexpected file name {path.name} (want es-<Country>-<year>-full-data.dta)")
    reader = pd.io.stata.StataReader(path)
    raw = reader.read(convert_categoricals=False)
    labels = pd.io.stata.StataReader(path)
    labelled = labels.read(convert_categoricals=True, columns=[c for c in ("a4a", "a6a") if c in raw.columns])
    df = raw[[c for c in KEEP_RAW if c in raw.columns]].copy()
    df["country"] = m["country"].replace("_", " ")
    df["survey_year"] = int(m["year"])
    df["iso3"] = ISO3.get(df["country"].iloc[0], "")
    df["sector"] = labelled["a4a"].astype(str) if "a4a" in labelled else "Unknown"
    df["size_class"] = labelled["a6a"].astype(str) if "a6a" in labelled else "Unknown"
    return df


def to_components(df: pd.DataFrame) -> pd.DataFrame:
    """Raw ES answers -> green.py components (0-1, NaN when unknown)."""
    out = df.copy()

    # Finance Gap
    out["fg_obstacle"] = _clean(out["k30"]) / 4

    if "k82" in out:                                   # 2023 round
        k82 = _clean(out["k82"])
        has_credit = k82.map({1.0: 1.0, 2.0: 1.0, 3.0: 1.0, 4.0: 0.0})
    else:                                              # 2025 round
        loan, line = _yes(out["k82a"]), _yes(out["k82b"])
        has_credit = pd.concat([loan, line], axis=1).max(axis=1, skipna=True)
        has_credit = has_credit.where(loan.notna() | line.notna())
    out["fg_no_credit"] = 1.0 - has_credit

    if "k162" in out:
        k162 = _clean(out["k162"])
        applied = k162.map({1.0: 1.0, 2.0: 1.0, 3.0: 1.0, 4.0: 0.0})
    else:
        a, b = _yes(out["k162a"]), _yes(out["k162b"])
        applied = pd.concat([a, b], axis=1).max(axis=1, skipna=True).where(a.notna() | b.notna())
    outcome = _clean(out["k20a1"])
    reason = _clean(out["k17"])
    rejected = pd.Series(np.nan, index=out.index)
    rejected[(applied == 1) & outcome.isin([1, 2, 4])] = 0.0      # approved or withdrawn
    rejected[(applied == 1) & (outcome == 3)] = 1.0              # rejected
    rejected[(applied == 0) & (reason == 1)] = 0.0               # no need
    rejected[(applied == 0) & reason.between(2, 7)] = 1.0        # discouraged borrower
    out["fg_rejected"] = rejected

    out["fg_self_fin"] = (_clean(out["k3a"]) / 100).clip(0, 1)

    # Green (reduced, see green.ES_GS_WEIGHTS)
    out["gs_monitor"] = _yes(out["ge7"])
    out["gs_energy"] = _yes(out["ge8d"])

    # Electricity intensity: annual cost / annual sales, in local currency (the ratio
    # cancels it). 2023 rounds ask the annual cost (n2b); 2025 rounds ask the monthly
    # cost (c32b), so x 12. Percentile within country x sector, inverted (green.elec_component).
    if "n2b" in out:
        out["elec_cost_annual"] = _clean(out["n2b"])
    elif "c32b" in out:
        out["elec_cost_annual"] = _clean(out["c32b"]) * 12
    else:
        out["elec_cost_annual"] = np.nan
    out["sales_annual"] = _clean(out["d2"]) if "d2" in out else np.nan
    out["gs_elec"] = green.elec_component(out, "elec_cost_annual", "sales_annual")

    out["wstrict"] = pd.to_numeric(out["wstrict"], errors="coerce")
    out["data_source"] = DATA_SOURCE
    out["is_synthetic"] = False
    return out


def load_all(dataset_dir: Path = DATASET, africa_only: bool = True) -> pd.DataFrame:
    files = sorted(Path(dataset_dir).glob("es-*-full-data.dta"))
    if not files:
        raise FileNotFoundError(f"no es-*-full-data.dta files in {dataset_dir}")
    # Components per file: the 2023 and 2025 rounds use different credit codes,
    # and after a concat every row would "have" both sets of columns.
    frames = [to_components(read_survey(p)) for p in files]
    df = pd.concat(frames, ignore_index=True)
    if africa_only:
        df = df[df["country"].isin(AFRICA)].reset_index(drop=True)
    df["firm_key"] = df["iso3"] + "_" + df["survey_year"].astype(str) + "_" + df["idstd"].astype(str)
    if df["firm_key"].duplicated().any():
        raise ValueError("duplicate firm ids within a survey")
    # wstrict scales to each country's firm population (Tanzania and Uganda carry
    # ~80% of the pooled weight), so pooled medians and Y% would mostly describe
    # them. Rescale so every country counts equally; within-country shares are unchanged.
    df["weight"] = df["wstrict"] / df.groupby("country")["wstrict"].transform("sum")
    return df


def country_table(res: green.MatrixResult) -> pd.DataFrame:
    """Committed table: firms aggregated per country + a country-level quadrant.

    finance_gap / green_score are survey-weighted country means; the country
    quadrant splits those means at their median across countries. Firm shares
    per quadrant use the pooled firm-level split.
    """
    summ = green.firm_summary(res, weight_col=WEIGHT, by=("country", "iso3", "survey_year"))
    summ["quadrant"], _, _ = green.assign_quadrant(summ["finance_gap"], summ["green_score"])
    summ = summ.rename(columns={"share_priority": "share_priority_firms", "share_support": "share_conditions_firms",
                                "share_sustainable": "share_partners_firms", "share_monitor": "share_monitor_firms"})
    cols = ["country", "iso3", "survey_year", "n_firms", "finance_gap", "green_score", "quadrant",
            "share_priority_firms", "share_conditions_firms", "share_partners_firms", "share_monitor_firms",
            "data_source"]
    return summ[cols].sort_values("share_priority_firms", ascending=False).reset_index(drop=True)


def run(dataset_dir: Path = DATASET, out_dir: Path = ARTIFACTS, processed: Path = PROCESSED,
        africa_only: bool = True, verbose: bool = True) -> dict:
    firms = load_all(dataset_dir, africa_only)
    cfg = {"gs_weights": green.ES_GS_WEIGHTS, "gs_min_items": green.ES_GS_MIN_ITEMS}
    res = green.compute(firms, "firm", weight_col=WEIGHT, **cfg)

    processed = Path(processed)
    processed.parent.mkdir(parents=True, exist_ok=True)
    local_cols = ["firm_key", "country", "iso3", "survey_year", "sector", "size_class", "wstrict", WEIGHT,
                  *green.FG_WEIGHTS, *green.ES_GS_WEIGHTS, "finance_gap", "green_score",
                  "n_fg_items", "n_gs_items", "quadrant", "data_source", "is_synthetic"]
    res.table[local_cols].to_parquet(processed, index=False)

    table = country_table(res)
    problems = check_table(table, "green_matrix_country")
    if problems:
        raise ValueError("; ".join(problems))

    checks = green.run_checks(firms, "firm", weight_col=WEIGHT, **cfg)
    scored = res.table[res.table["quadrant"].notna()]
    checks.update({
        "plan": "B-1",
        "countries": {r.country: {"survey_year": int(r.survey_year), "n_firms": int(r.n_firms),
                                  "y_share": round(float(r.share_priority_firms), 4)}
                      for r in table.itertuples()},
        "weighting": "wstrict rescaled so each country's firms sum to 1 (every country counts equally)",
        "y_share_by_size": {k: round(green.y_share(g, WEIGHT), 4)
                            for k, g in scored.groupby("size_class")},
        "green_items_used": ["ge7 monitors CO2 emissions", "ge8d adopted energy-management measures",
                             "electricity cost / sales (n2b in 2023, c32b x 12 in 2025; d2 sales), "
                             "percentile within country x sector, inverted"],
        "green_items_not_available": ["ge8b climate measures", "ge7b CO2 target"],
        "gs_elec_coverage": {c: round(float(g["gs_elec"].notna().mean()), 4)
                             for c, g in firms.groupby("country")},
        "y_definition": ("survey-weighted share of firms with finance_gap above the pooled median "
                         f"({res.fg_median:.3f}) and green_score above the pooled median ({res.gs_median:.2f})"
                         + (", i.e. at least one green practice" if res.gs_median == 0 else "")),
    })
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out_dir / "green_matrix_country.parquet", index=False)
    (out_dir / "green_checks.json").write_text(json.dumps(checks, indent=2) + "\n")

    _register(out_dir, ["green_matrix_country.parquet", "green_checks.json"])

    if verbose:
        print(f"Firms: {res.n_rows} ({res.n_dropped} dropped, too few items) from "
              f"{', '.join(sorted(firms['country'].unique()))}")
        print(f"Y% = {res.y_share:.1%} of firms are 'Priority for green lending' "
              f"(equal weights: {checks['y_share_equal_weights']:.1%})")
        print(f"Sensitivity: max {checks['sensitivity']['max_share_switched']:.1%} switch quadrant "
              f"(target < 10%)")
        print(table[["country", "n_firms", "finance_gap", "green_score", "quadrant",
                     "share_priority_firms"]].to_string(index=False))
    return {"result": res, "table": table, "checks": checks}


def _register(out_dir: Path, names: list[str]) -> None:
    """Add sha256 entries for these artifacts to manifest.json without touching anything else.

    (artifacts.finalize() also rewrites manifest['environment'], which must keep
    describing the machine that pickled the model, so it isn't called here.)
    """
    from greenlend.artifacts import MANIFEST, sha256

    path = Path(out_dir) / MANIFEST
    manifest = json.loads(path.read_text()) if path.exists() else {"data": {}, "models": {}}
    entries = manifest.setdefault("artifacts", {})
    for n in names:
        p = Path(out_dir) / n
        entries[n] = {"sha256": sha256(p), "bytes": p.stat().st_size}
    manifest["artifacts"] = dict(sorted(entries.items()))
    path.write_text(json.dumps(manifest, indent=2) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true", help="include non-African survey files")
    ap.add_argument("--dataset-dir", type=Path, default=DATASET)
    ap.add_argument("--out-dir", type=Path, default=ARTIFACTS)
    args = ap.parse_args()
    run(args.dataset_dir, args.out_dir, africa_only=not args.all)


if __name__ == "__main__":
    main()
