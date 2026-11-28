"""Step 6: out-of-fold scores → X%, local per-person list, deployed priority cohorts.

Runs after `train_a` (needs its metrics.json for the winner, config and bankable_bar).

What it does
1. Out-of-fold (OOF) scores for ALL labelled rows: each person is scored by a model
   that never saw them (same winner and config as Step 5, k-fold).
2. Reuses the bars from metrics.json (per country by default). Never recomputed here.
3. Flags the unbanked who "look bankable": bank_account == 0 and oof >= their country's bar.
4. X% = flagged / unbanked, overall and per country.
5. Local only (gitignored): artifacts/priority_list.parquet, one row per person,
   score + SHAP explanation text (Step 7, deployed model) + product, NO raw features.
6. Committed: artifacts/priority_cohorts.parquet, unbanked grouped by
   country × location_type × cellphone_access × job_type, cohorts < 20 suppressed,
   passes data_policy.check_table().
7. Adds a "priority" section to metrics.json (X%, sensitivity p25/p50/p75, suppression).

Usage
    python -m greenlend.priority                    # artifacts/ (run after `make train`)
    python -m greenlend.priority --out-dir /tmp/x   # needs /tmp/x/metrics.json from a train run there
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from greenlend import artifacts, schemas
from greenlend.data_policy import MIN_COHORT_SIZE, check_table
from greenlend.explain import Explainer, explain_rows, suggest_product
from greenlend.train_a import DEFAULT_DATA, DEFAULT_OUT, FEATURES, Config, build_models, cross_validate, row_bars

ZINDI_SOURCE = "zindi_financial_inclusion_africa"
COHORT_KEYS = ["country", "location_type", "cellphone_access", "job_type"]
ALTERNATIVE_KEY = "education_level"  # reported for comparison; the contract uses job_type
COUNTRY_CODE = {"Kenya": "KE", "Rwanda": "RW", "Tanzania": "TZ", "Uganda": "UG"}

SEGMENT_BANKED = "banked_like"
SEGMENT_HIGH = "underserved_likely"
SEGMENT_LOW = "low"

COHORT_COLUMNS = [
    "cohort_id", *COHORT_KEYS, "n_unbanked", "share_look_bankable", "avg_score",
    "suggested_product", "representative_profile", "data_source",
]
LIST_COLUMNS = [
    "profile_id", "country", "gender_of_respondent", "location_type", "bank_account",
    "inclusion_score", "segment", "explanation_text", "suggested_product",
]


# --- Helpers -------------------------------------------------------------------

def _mode(values: pd.Series) -> Any:
    """Most frequent value; ties broken alphabetically so the result is deterministic."""
    counts = values.astype(str).value_counts()
    top = counts[counts == counts.max()].index
    return sorted(top)[0]


def representative_profile(group: pd.DataFrame) -> dict[str, Any]:
    """Typical profile of a cohort: mode of each categorical feature, rounded median
    of each numeric one. It is a summary, not a real person."""
    profile: dict[str, Any] = {col: _mode(group[col]) for col in schemas.CAT_FEATURES}
    for col in schemas.NUM_FEATURES:
        profile[col] = int(round(float(group[col].median())))
    return {k: profile[k] for k in FEATURES}


def cohort_id(keys: dict[str, str]) -> str:
    parts = [COUNTRY_CODE[keys["country"]], keys["location_type"], keys["cellphone_access"], keys["job_type"]]
    return "-".join(p.replace("/", "_").replace(" ", "_") for p in parts)


def suppression(unbanked: pd.DataFrame, keys: list[str]) -> dict[str, Any]:
    sizes = unbanked.groupby(keys, observed=True).size()
    small = sizes[sizes < MIN_COHORT_SIZE]
    return {
        "keys": keys,
        "n_cohorts_total": int(len(sizes)),
        "n_cohorts_kept": int((sizes >= MIN_COHORT_SIZE).sum()),
        "n_cohorts_suppressed": int(len(small)),
        "n_people_suppressed": int(small.sum()),
        "share_people_suppressed": float(small.sum() / len(unbanked)),
    }


# --- Builders --------------------------------------------------------------------

def build_cohorts(df: pd.DataFrame, oof: np.ndarray, bar: float | np.ndarray) -> pd.DataFrame:
    """Aggregate the unbanked into cohorts; drop cohorts under MIN_COHORT_SIZE.
    `bar` is one number or one bar per row (the person's country bar)."""
    bar = np.broadcast_to(np.asarray(bar, dtype=float), oof.shape)
    unbanked = df.assign(_score=oof, _bar=bar)[df[schemas.TARGET] == 0]
    rows = []
    for key_values, g in unbanked.groupby(COHORT_KEYS, observed=True, sort=True):
        if len(g) < MIN_COHORT_SIZE:
            continue
        keys = dict(zip(COHORT_KEYS, map(str, key_values)))
        profile = representative_profile(g)
        rows.append({
            "cohort_id": cohort_id(keys),
            **keys,
            "n_unbanked": int(len(g)),
            "share_look_bankable": float((g["_score"] >= g["_bar"]).mean()),
            "avg_score": float(g["_score"].mean()),
            "suggested_product": suggest_product(profile),
            "representative_profile": json.dumps(profile, sort_keys=True),
            "data_source": ZINDI_SOURCE,
        })
    cohorts = pd.DataFrame(rows, columns=COHORT_COLUMNS)
    reach = cohorts["share_look_bankable"] * cohorts["n_unbanked"]
    return cohorts.assign(_reach=reach).sort_values(["_reach", "cohort_id"], ascending=[False, True]) \
        .drop(columns="_reach").reset_index(drop=True)


def build_priority_list(df: pd.DataFrame, oof: np.ndarray, bar: float | np.ndarray,
                        explainer: Explainer | None = None, bar_policy: str = "per_country") -> pd.DataFrame:
    """One row per person, no raw features. LOCAL ONLY (gitignored, never deployed).

    explanation_text is precomputed (Step 7.8): SHAP reasons from the deployed model
    `explainer`, applied to the person's OOF score. Without an explainer, a short
    score-only sentence is used (tests, or before Step 7)."""
    bar = np.broadcast_to(np.asarray(bar, dtype=float), oof.shape)
    y = df[schemas.TARGET].to_numpy()
    segment = np.where(y == 1, SEGMENT_BANKED, np.where(oof >= bar, SEGMENT_HIGH, SEGMENT_LOW))
    products = [suggest_product(r) for r in df[["job_type", "cellphone_access"]].to_dict("records")]
    out = pd.DataFrame({
        "profile_id": df["profile_id"].to_numpy(),
        "country": df["country"].astype(str).to_numpy(),
        "gender_of_respondent": df["gender_of_respondent"].astype(str).to_numpy(),  # audit only
        "location_type": df["location_type"].astype(str).to_numpy(),
        "bank_account": y,
        "inclusion_score": oof.round(4),
        "segment": segment,
        "suggested_product": products,
    })
    if explainer is not None:
        texts = [d["text"] for d in explain_rows(explainer, df[FEATURES].reset_index(drop=True),
                                                 out["inclusion_score"].to_numpy(), bar, bar_policy)]
    else:
        texts = [f"Inclusion score {s * 100:.0f}/100. Suggested first product: {p}."
                 for s, p in zip(out["inclusion_score"], out["suggested_product"])]
    out["explanation_text"] = [("Already has an account. " if acc == 1 else "") + t
                               for acc, t in zip(y, texts)]
    return out[LIST_COLUMNS].sort_values(["country", "inclusion_score"], ascending=[True, False]) \
        .reset_index(drop=True)


# --- Main ------------------------------------------------------------------------

def run(data_path: Path = DEFAULT_DATA, out_dir: Path = DEFAULT_OUT, verbose: bool = True) -> dict[str, Any]:
    out_dir = Path(out_dir)
    log = print if verbose else (lambda *a, **k: None)
    t0 = time.time()

    metrics_path = out_dir / "metrics.json"
    if not metrics_path.exists():
        raise FileNotFoundError(f"{metrics_path} not found. Run `make train` first.")
    if not Path(data_path).exists():
        raise FileNotFoundError(f"{data_path} not found. Run `make etl` first.")
    metrics = json.loads(metrics_path.read_text())
    cfg = Config(**metrics["config"])
    policy = metrics.get("bar_policy", "global")
    bars = {"global": float(metrics["bankable_bar"]), "by_country": metrics.get("bankable_bar_by_country", {})}
    winner = metrics["winner"]

    df = pd.read_parquet(data_path)
    X, y = df[FEATURES], df[schemas.TARGET].to_numpy()
    countries = df["country"].astype(str).to_numpy()
    bar = row_bars(countries, bars, policy)  # 2. reuse, never recompute
    strata = df[schemas.TARGET].astype(str) + "_" + df["country"].astype(str)
    pos_weight = float((y == 0).sum() / (y == 1).sum())

    # 1. OOF scores over all rows, same winner + config as Step 5
    pipe = build_models(pos_weight, cfg)[winner]
    oof_metrics, oof = cross_validate(pipe, X, y, strata, cfg)
    log(f"OOF {winner} on all {len(df):,} rows ({cfg.n_splits}-fold): "
        f"PR-AUC {oof_metrics['pr_auc']['mean']:.3f} · bar policy {policy} (bars from metrics.json)")

    # 3–4. X% overall and per country
    unbanked = y == 0
    flagged = unbanked & (oof >= bar)
    x_pct = float(flagged.sum() / unbanked.sum())
    by_country = {}
    for c in schemas.COUNTRIES:
        m = (df["country"] == c).to_numpy() & unbanked
        by_country[c] = {"n_unbanked": int(m.sum()), "n_look_bankable": int((m & flagged).sum()),
                         "x_pct": float((m & flagged).sum() / m.sum()) if m.any() else None}
    log(f"X% = {x_pct:.1%} of the unbanked look bankable ({int(flagged.sum()):,} of {int(unbanked.sum()):,}) · "
        + " · ".join(f"{c} {v['x_pct']:.1%}" for c, v in by_country.items()))

    # 4b. Sensitivity: X% if the bar were the p25 / p50 / p75 of account holders' scores
    sensitivity = {}
    for name, v in (metrics.get("bar_sensitivity") or {}).items():
        b = row_bars(countries, v["bars"], policy)
        f = unbanked & (oof >= b)
        sensitivity[name] = {
            "quantile": v["quantile"],
            "x_pct": float(f.sum() / unbanked.sum()),
            "n_look_bankable": int(f.sum()),
            "by_country": {c: float((f & (countries == c)).sum() / (unbanked & (countries == c)).sum())
                           for c in schemas.COUNTRIES if (unbanked & (countries == c)).any()},
        }
    if sensitivity:
        log("Sensitivity (OOF X%): " + " · ".join(f"{n} {v['x_pct']:.1%}" for n, v in sensitivity.items()))

    # 5. Local per-person list (gitignored)
    explainer = Explainer(joblib.load(out_dir / "model_a_africa.joblib"))
    plist = build_priority_list(df, oof, bar, explainer, policy)
    plist.to_parquet(out_dir / "priority_list.parquet", index=False)

    # 6. Deployed cohorts
    cohorts = build_cohorts(df, oof, bar)
    problems = check_table(cohorts, "priority_cohorts")
    if problems:
        raise ValueError(f"data policy violation, not writing cohorts: {problems}")
    cohorts.to_parquet(out_dir / "priority_cohorts.parquet", index=False)

    unbanked_df = df[unbanked]
    supp = suppression(unbanked_df, COHORT_KEYS)
    supp_alt = suppression(unbanked_df, COHORT_KEYS[:3] + [ALTERNATIVE_KEY])
    log(f"Cohorts: {supp['n_cohorts_kept']} kept, {supp['n_cohorts_suppressed']} suppressed (< {MIN_COHORT_SIZE}) "
        f"= {supp['n_people_suppressed']:,} people ({supp['share_people_suppressed']:.1%} of the unbanked). "
        f"With {ALTERNATIVE_KEY}: {supp_alt['share_people_suppressed']:.1%} suppressed")

    # 7. metrics.json "priority" section
    metrics["priority"] = {
        "model_version": metrics["model_version"],
        "oof": {"model": winner, "n_splits": cfg.n_splits, "n_rows": int(len(df)), "metrics": oof_metrics},
        "bar_policy": policy,
        "bars": bars,
        "x_pct_unbanked_look_bankable": x_pct,
        "x_pct_sensitivity": sensitivity,
        "n_unbanked": int(unbanked.sum()),
        "n_look_bankable": int(flagged.sum()),
        "by_country": by_country,
        "cohort_grouping": COHORT_KEYS,
        "cohort_grouping_reason": "job_type matches the API contract filter (`job`); "
                                  f"{ALTERNATIVE_KEY} shown for comparison only",
        "min_cohort_size": MIN_COHORT_SIZE,
        "suppression": supp,
        "suppression_alternative": supp_alt,
        "n_cohorts": int(len(cohorts)),
        "people_in_cohorts": int(cohorts["n_unbanked"].sum()),
    }
    metrics_path.write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n")
    artifacts.finalize(out_dir, verbose=verbose)  # 8. hashes must be taken after the last write
    log(f"Saved priority_cohorts.parquet ({len(cohorts)} rows, committed), priority_list.parquet "
        f"({len(plist):,} rows, LOCAL ONLY), metrics.json 'priority' · {time.time() - t0:.0f}s")
    return metrics["priority"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Step 6: OOF scores, X%, priority cohorts")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run(args.data, args.out_dir)


if __name__ == "__main__":
    main()
