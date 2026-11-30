"""Step 5: train and evaluate Model A (Inclusion Likelihood) on Zindi.

What it does
1. Hold out 20% (stratified on bank_account x country). Never touched until the end.
2. 5-fold CV on the other 80% for a LogReg baseline and LightGBM.
   Metrics: PR-AUC, ROC-AUC, recall@top-10% (not accuracy: the base rate is 14%).
3. Pick the model with the best mean CV PR-AUC.
4. Operating point: bankable_bar = median out-of-fold score of account holders,
   one per country by default (--bar-policy global for a single bar). These are
   the ONLY thresholds the product uses. Also: X% sensitivity at p25/p75, and
   LightGBM vs LogReg per fold + paired bootstrap. F1 threshold = reference_only.
5. Refit the winner on the 80%, evaluate once on the hold-out:
   metrics, fairness at the operating bars and at one global bar, calibration bins.
6. Refit the winner on all labelled rows and save it for serving.
7. Write metrics.json and merge the model entry into manifest.json.

Usage
    python -m greenlend.train_a                       # full run → artifacts/
    python -m greenlend.train_a --quick               # fast smoke run (fewer trees, 3 folds)
    python -m greenlend.train_a --out-dir /tmp/try    # write somewhere else
    python -m greenlend.train_a --calibrate           # optional: no class weights + isotonic calibration
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from greenlend import artifacts, schemas

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "data" / "processed" / "zindi_clean.parquet"
DEFAULT_OUT = ROOT / "artifacts"
TRAIN_FILE = "dataset/Financial_Inclusion_in_Africa_Train.csv"
BAR_CHECK_TOLERANCE = 0.03  # max gap (share of the unbanked) between deployed-model X% and reference X%

FEATURES = schemas.MODEL_FEATURES
GROUP_COLUMNS = {  # audited at the operating point; gender is never a feature
    "gender": "gender_of_respondent",
    "location": "location_type",
    "country": "country",
}
RECALL_GAP_FLAG = 0.10  # flag fairness gaps above 10 percentage points
BAR_QUANTILES = {"p25": 0.25, "p50": 0.50, "p75": 0.75}  # sensitivity; p50 = bankable_bar
BAR_POLICIES = ("per_country", "global")


@dataclass
class Config:
    seed: int = 42
    test_size: float = 0.20
    n_splits: int = 5
    top_k: float = 0.10
    n_estimators: int = 400
    learning_rate: float = 0.05
    num_leaves: int = 31
    calibrate: bool = False
    bar_policy: str = "per_country"   # "per_country" | "global"
    n_bootstrap: int = 1000            # hold-out LightGBM vs LogReg comparison

    @classmethod
    def quick(cls, **kw) -> "Config":
        return cls(n_splits=3, n_estimators=60, n_bootstrap=100, **kw)


# --- Models ----------------------------------------------------------------

def _encoder() -> OneHotEncoder:
    # Rare levels (EDA: n = 8 or 35) are grouped as "infrequent"; unseen levels map there too.
    return OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=30, sparse_output=False)


def build_models(pos_weight: float, cfg: Config, cat: list[str] | None = None,
                 num: list[str] | None = None) -> dict[str, Pipeline]:
    """Return the two candidate pipelines. Encoding lives inside each pipeline.
    `cat` / `num` default to Model A Africa's features (A-Global passes its own)."""
    weight = None if cfg.calibrate else "balanced"
    cat = list(cat or schemas.CAT_FEATURES)
    num = list(num or schemas.NUM_FEATURES)

    logreg = Pipeline([
        ("pre", ColumnTransformer([
            ("cat", _encoder(), cat),
            ("num", StandardScaler(), num),
        ])),
        ("model", LogisticRegression(max_iter=2000, class_weight=weight)),
    ])

    lgbm_model = LGBMClassifier(
        n_estimators=cfg.n_estimators,
        learning_rate=cfg.learning_rate,
        num_leaves=cfg.num_leaves,
        min_child_samples=30,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        scale_pos_weight=1.0 if cfg.calibrate else pos_weight,
        random_state=cfg.seed, verbose=-1,
    )
    if cfg.calibrate:
        lgbm_model = CalibratedClassifierCV(lgbm_model, method="isotonic", cv=5)
    lgbm = Pipeline([
        ("pre", ColumnTransformer([
            ("cat", _encoder(), cat),
            ("num", "passthrough", num),
        ])),
        ("model", lgbm_model),
    ])
    return {"logreg": logreg, "lgbm": lgbm}


# --- Metrics -----------------------------------------------------------------

def recall_at_k(y: np.ndarray, score: np.ndarray, k: float = 0.10) -> float:
    """Share of all positives found in the top-k fraction of scores."""
    n_top = max(1, int(round(len(score) * k)))
    top = np.argsort(-score, kind="stable")[:n_top]
    return float(y[top].sum() / max(1, y.sum()))


def ranking_metrics(y: np.ndarray, score: np.ndarray, k: float) -> dict[str, float]:
    return {
        "pr_auc": float(average_precision_score(y, score)),
        "roc_auc": float(roc_auc_score(y, score)),
        f"recall_at_{int(k * 100)}": recall_at_k(y, score, k),
    }


def at_threshold(y: np.ndarray, score: np.ndarray, bar: float) -> dict[str, float]:
    flag = score >= bar
    tp = int((flag & (y == 1)).sum())
    unbanked = y == 0
    return {
        "n": int(len(y)),
        "n_account": int(y.sum()),
        "flag_rate": float(flag.mean()),
        "recall": float(tp / max(1, y.sum())),
        "precision": float(tp / max(1, flag.sum())),
        # X%: share of the unbanked who look at least as bankable as a typical account holder
        "x_pct_unbanked_look_bankable": float(flag[unbanked].mean()) if unbanked.any() else float("nan"),
    }


def f1_threshold(y: np.ndarray, score: np.ndarray) -> float:
    p, r, t = precision_recall_curve(y, score)
    f1 = 2 * p * r / np.clip(p + r, 1e-12, None)
    return float(t[np.nanargmax(f1[:-1])])


def compute_bars(score: np.ndarray, y: np.ndarray, countries: np.ndarray, q: float = 0.5) -> dict:
    """Quantile q of the scores of account holders: overall and per country."""
    by_country = {c: float(np.quantile(score[(countries == c) & (y == 1)], q))
                  for c in schemas.COUNTRIES if ((countries == c) & (y == 1)).any()}
    return {"global": float(np.quantile(score[y == 1], q)), "by_country": by_country}


def row_bars(countries: np.ndarray, bars: dict, policy: str) -> np.ndarray:
    """One bar per row: the person's country bar (per_country) or the global bar."""
    if policy == "global":
        return np.full(len(countries), bars["global"])
    return np.array([bars["by_country"].get(c, bars["global"]) for c in countries], dtype=float)


def gap_summary(fairness: dict) -> dict:
    return {name: {"recall_gap": f["recall_gap"], "flagged": f["flagged"],
                   "recall_by_group": {g: r["recall"] for g, r in f["groups"].items()}}
            for name, f in fairness.items()}


def compare_models(y: np.ndarray, s_a: np.ndarray, s_b: np.ndarray, k: float, n_boot: int, seed: int) -> dict:
    """Hold-out difference a − b with a paired bootstrap 95% CI (same resampled rows for both)."""
    rng = np.random.default_rng(seed)
    key = f"recall_at_{int(k * 100)}"
    point = {m: ranking_metrics(y, s_a, k)[m] - ranking_metrics(y, s_b, k)[m] for m in ("pr_auc", key)}
    draws = {m: [] for m in point}
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        a, b = ranking_metrics(y[i], s_a[i], k), ranking_metrics(y[i], s_b[i], k)
        for m in point:
            draws[m].append(a[m] - b[m])
    return {m: {"diff": point[m], "ci95": [float(np.quantile(draws[m], 0.025)), float(np.quantile(draws[m], 0.975))],
                "share_boot_a_better": float(np.mean(np.array(draws[m]) > 0))}
            for m in point}


def fairness_table(df: pd.DataFrame, y: np.ndarray, score: np.ndarray, bar: float | np.ndarray) -> dict:
    """Metrics per group at the operating point. `bar` is one number or one bar per row."""
    bar = np.broadcast_to(np.asarray(bar, dtype=float), score.shape)
    out: dict = {}
    groups = {**GROUP_COLUMNS, "gender_x_location": None}
    for name, col in groups.items():
        keys = (df["gender_of_respondent"] + " · " + df["location_type"]) if col is None else df[col]
        rows = {}
        for level in sorted(keys.unique()):
            m = (keys == level).to_numpy()
            rows[level] = at_threshold(y[m], score[m], bar[m])
        recalls = [r["recall"] for r in rows.values()]
        out[name] = {
            "groups": rows,
            "recall_gap": float(max(recalls) - min(recalls)),
            "flagged": bool(max(recalls) - min(recalls) > RECALL_GAP_FLAG),
        }
    return out


def calibration_bins(y: np.ndarray, score: np.ndarray, n_bins: int = 10) -> list[dict]:
    bins = pd.qcut(score, q=n_bins, labels=False, duplicates="drop")
    frame = pd.DataFrame({"bin": bins, "score": score, "y": y})
    agg = frame.groupby("bin").agg(n=("y", "size"), mean_score=("score", "mean"), account_rate=("y", "mean"))
    return [{"bin": int(b) + 1, **{k: (int(v) if k == "n" else float(v)) for k, v in row.items()}}
            for b, row in agg.iterrows()]


# --- Training ----------------------------------------------------------------

def cross_validate(pipe: Pipeline, X: pd.DataFrame, y: np.ndarray, strata: pd.Series, cfg: Config) -> tuple[dict, np.ndarray]:
    """Return mean/std CV metrics and out-of-fold scores."""
    cv = StratifiedKFold(n_splits=cfg.n_splits, shuffle=True, random_state=cfg.seed)
    oof = np.zeros(len(y))
    folds = []
    for tr, va in cv.split(X, strata):
        model = _fresh(pipe).fit(X.iloc[tr], y[tr])
        oof[va] = model.predict_proba(X.iloc[va])[:, 1]
        folds.append(ranking_metrics(y[va], oof[va], cfg.top_k))
    summary = {m: {"mean": float(np.mean([f[m] for f in folds])), "std": float(np.std([f[m] for f in folds])),
                   "folds": [float(f[m]) for f in folds]}
               for m in folds[0]}
    return summary, oof


def _fresh(pipe: Pipeline) -> Pipeline:
    from sklearn.base import clone
    return clone(pipe)


def _git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def train(data_path: Path = DEFAULT_DATA, out_dir: Path = DEFAULT_OUT, cfg: Config | None = None,
          manifest_path: Path | None = None, verbose: bool = True) -> dict:
    cfg = cfg or Config()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(manifest_path) if manifest_path else out_dir / "manifest.json"
    log = print if verbose else (lambda *a, **k: None)
    t0 = time.time()

    if not Path(data_path).exists():
        raise FileNotFoundError(f"{data_path} not found. Run `make etl` first.")
    df = pd.read_parquet(data_path)
    assert "gender_of_respondent" not in FEATURES, "gender must never be a model input"

    X, y = df[FEATURES], df[schemas.TARGET].to_numpy()
    strata = df[schemas.TARGET].astype(str) + "_" + df["country"]
    pos_weight = float((y == 0).sum() / (y == 1).sum())

    # 1. Hold-out split
    idx_tr, idx_ho = train_test_split(np.arange(len(df)), test_size=cfg.test_size,
                                      stratify=strata, random_state=cfg.seed)
    X_tr, y_tr, X_ho, y_ho = X.iloc[idx_tr], y[idx_tr], X.iloc[idx_ho], y[idx_ho]
    log(f"Data: {len(df):,} rows · base rate {y.mean():.1%} · train {len(idx_tr):,} / hold-out {len(idx_ho):,}")

    # 2. Cross-validation of both candidates
    models = build_models(pos_weight, cfg)
    cv_results, oof_scores = {}, {}
    for name, pipe in models.items():
        cv_results[name], oof_scores[name] = cross_validate(pipe, X_tr, y_tr, strata.iloc[idx_tr], cfg)
        m = cv_results[name]
        log(f"CV {name:<7} PR-AUC {m['pr_auc']['mean']:.3f} ± {m['pr_auc']['std']:.3f} · "
            f"ROC-AUC {m['roc_auc']['mean']:.3f} · recall@{int(cfg.top_k*100)}% "
            f"{m[f'recall_at_{int(cfg.top_k*100)}']['mean']:.3f}")

    # 3. Winner by mean CV PR-AUC
    winner = max(cv_results, key=lambda n: cv_results[n]["pr_auc"]["mean"])
    oof = oof_scores[winner]

    # 4. Operating point from out-of-fold scores on the 80%.
    # bankable_bar = median OOF score of account holders, per country by default
    # (team decision 2026-11-28: one global bar under-selects low-base-rate groups).
    if cfg.bar_policy not in BAR_POLICIES:
        raise ValueError(f"bar_policy must be one of {BAR_POLICIES}")
    c_tr, c_ho, c_all = (df["country"].astype(str).to_numpy()[i] for i in (idx_tr, idx_ho, np.arange(len(df))))
    bars_q = {name: compute_bars(oof, y_tr, c_tr, q) for name, q in BAR_QUANTILES.items()}
    bars = bars_q["p50"]
    bankable_bar = bars["global"]
    f1_thr = f1_threshold(y_tr, oof)
    by_c = " · ".join(f"{c} {v:.3f}" for c, v in bars["by_country"].items())
    log(f"Winner: {winner} · bar policy {cfg.bar_policy} · global bar {bankable_bar:.4f} · per country: {by_c} "
        f"(F1 threshold {f1_thr:.4f}, reference only)")

    # 5. Hold-out evaluation (fit on 80%, score the 20% once)
    fitted = _fresh(models[winner]).fit(X_tr, y_tr)
    s_ho = fitted.predict_proba(X_ho)[:, 1]
    df_ho = df.iloc[idx_ho].reset_index(drop=True)
    bar_ho = row_bars(c_ho, bars, cfg.bar_policy)
    bar_ho_global = row_bars(c_ho, bars, "global")
    s_ho_logreg = _fresh(models["logreg"]).fit(X_tr, y_tr).predict_proba(X_ho)[:, 1] if winner != "logreg" else None
    holdout = {
        **ranking_metrics(y_ho, s_ho, cfg.top_k),
        "at_bankable_bar": at_threshold(y_ho, s_ho, bar_ho),
        "at_global_bar": at_threshold(y_ho, s_ho, bar_ho_global),
        "baseline_logreg": ranking_metrics(y_ho, s_ho_logreg, cfg.top_k) if s_ho_logreg is not None else None,
    }
    fairness = fairness_table(df_ho, y_ho, s_ho, bar_ho)
    fairness_global = fairness_table(df_ho, y_ho, s_ho, bar_ho_global)
    calib = calibration_bins(y_ho, s_ho)
    log(f"Hold-out {winner}: PR-AUC {holdout['pr_auc']:.3f} · ROC-AUC {holdout['roc_auc']:.3f} · "
        f"X% (unbanked flagged) {holdout['at_bankable_bar']['x_pct_unbanked_look_bankable']:.1%} "
        f"(global bar: {holdout['at_global_bar']['x_pct_unbanked_look_bankable']:.1%})")
    log("  fairness recall gap       global bar → per-country bar")
    for name in fairness:
        g0, g1 = fairness_global[name]["recall_gap"], fairness[name]["recall_gap"]
        mark = "  ⚠ gap > 10 pts" if fairness[name]["flagged"] else ""
        log(f"  {name:<24}{g0*100:5.1f} pts → {g1*100:5.1f} pts{mark}")

    # 5b. Is LightGBM really better than the baseline? Per-fold and paired bootstrap.
    k = f"recall_at_{int(cfg.top_k * 100)}"
    model_comparison = None
    if s_ho_logreg is not None:
        fold_diff = {m: np.subtract(cv_results[winner][m]["folds"], cv_results["logreg"][m]["folds"])
                     for m in ("pr_auc", k)}
        model_comparison = {
            "cv_per_fold_diff": {m: {"diffs": d.tolist(), "mean": float(d.mean()), "n_folds_better": int((d > 0).sum()),
                                     "n_folds": int(len(d))} for m, d in fold_diff.items()},
            "holdout_paired_bootstrap": compare_models(y_ho, s_ho, s_ho_logreg, cfg.top_k, cfg.n_bootstrap, cfg.seed),
            "n_bootstrap": cfg.n_bootstrap,
        }
        hb = model_comparison["holdout_paired_bootstrap"]
        log(f"{winner} − logreg: CV PR-AUC better in {model_comparison['cv_per_fold_diff']['pr_auc']['n_folds_better']}"
            f"/{cfg.n_splits} folds · hold-out PR-AUC {hb['pr_auc']['diff']:+.3f} "
            f"[95% CI {hb['pr_auc']['ci95'][0]:+.3f}, {hb['pr_auc']['ci95'][1]:+.3f}] · "
            f"{k} {hb[k]['diff']:+.3f} [{hb[k]['ci95'][0]:+.3f}, {hb[k]['ci95'][1]:+.3f}]")

    # 5c. Sensitivity of X% (and fairness) to how strict the bar is: p25 / p50 / p75
    sensitivity = {}
    for name, b in bars_q.items():
        rb = row_bars(c_ho, b, cfg.bar_policy)
        sensitivity[name] = {
            "quantile": BAR_QUANTILES[name],
            "bars": b,
            "holdout": at_threshold(y_ho, s_ho, rb),
            "fairness_gaps": {g: f["recall_gap"] for g, f in fairness_table(df_ho, y_ho, s_ho, rb).items()},
        }
    log("Bar sensitivity (hold-out X%): " + " · ".join(
        f"{n} {v['holdout']['x_pct_unbanked_look_bankable']:.1%}" for n, v in sensitivity.items()))

    # 6. Final model for serving: refit on all labelled rows
    final = _fresh(models[winner]).fit(X, y)
    model_file = "model_a_africa.joblib"
    joblib.dump(final, out_dir / model_file)

    # 6b. Bar consistency: the bars come from OOF scores of CV models, but the
    # service compares them with scores from `final`. Check both live on the same scale:
    # the share of the unbanked the deployed model puts at/above its bar should be
    # close to the reference X% (hold-out). In-sample scores are slightly optimistic.
    s_all = final.predict_proba(X)[:, 1]
    bar_all = row_bars(c_all, bars, cfg.bar_policy)
    x_ref = holdout["at_bankable_bar"]["x_pct_unbanked_look_bankable"]
    x_dep = float((s_all[y == 0] >= bar_all[y == 0]).mean())
    bar_check = {
        "x_pct_reference": x_ref,
        "x_pct_reference_source": "holdout 20%, model fit on train 80%",
        "x_pct_deployed_model": x_dep,
        "x_pct_deployed_model_source": "final model, all labelled rows (in-sample)",
        "abs_diff": abs(x_dep - x_ref),
        "tolerance": BAR_CHECK_TOLERANCE,
        "ok": bool(abs(x_dep - x_ref) <= BAR_CHECK_TOLERANCE),
    }
    mark = "ok" if bar_check["ok"] else f"⚠ differs by more than {BAR_CHECK_TOLERANCE:.0%}"
    log(f"Bar check: deployed model flags {x_dep:.1%} of the unbanked vs reference X% {x_ref:.1%} ({mark})")

    # 7. metrics.json + manifest merge
    version = f"africa-{date.today().isoformat()}-{_git_commit() or 'nogit'}"
    score_type = "calibrated_probability" if cfg.calibrate else "inclusion_score_uncalibrated"
    metrics = {
        "model_version": version,
        "score_type": score_type,
        "winner": winner,
        "base_rate": float(y.mean()),
        "config": cfg.__dict__,
        "features": FEATURES,
        "audit_only": list(schemas.AUDIT_ONLY),
        "n_rows": {"all": int(len(df)), "train_cv": int(len(idx_tr)), "holdout": int(len(idx_ho))},
        "cv": cv_results,
        "holdout": holdout,
        "bar_policy": cfg.bar_policy,
        "bankable_bar": bankable_bar,
        "bankable_bar_by_country": bars["by_country"],
        "bankable_bar_definition": "median out-of-fold score of account holders (train 80%); "
                                   "per country when bar_policy == 'per_country', else overall. "
                                   "'bankable_bar' is the overall value (reference when per_country).",
        "bankable_bar_source": f"oof_{cfg.n_splits}fold",
        "bankable_bar_check": bar_check,
        "bar_sensitivity": sensitivity,
        "model_comparison": model_comparison,
        "reference_only": {"f1_threshold": f1_thr},
        "fairness_at_bankable_bar": fairness,
        "fairness_at_global_bar": fairness_global,
        "fairness_comparison": {name: {"global_bar": fairness_global[name]["recall_gap"],
                                       "operating_bar": fairness[name]["recall_gap"]} for name in fairness},
        "calibration_bins": calib,
        "final_model_fit_on": "all labelled rows (train 80% + hold-out 20%)",
        "primary_metric": "pr_auc",
        "headline": {"pr_auc_holdout": holdout["pr_auc"], k: holdout[k]},
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")

    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"data": {}, "models": {}}
    manifest.setdefault("models", {})["africa"] = {
        "model_version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "trained_on": [TRAIN_FILE],
        "trained_on_sha256": manifest.get("data", {}).get(TRAIN_FILE, {}).get("sha256"),
        "score_type": score_type,
        "bar_policy": cfg.bar_policy,
        "bankable_bar": bankable_bar,
        "bankable_bar_by_country": bars["by_country"],
        "bankable_bar_source": f"oof_{cfg.n_splits}fold",
        "artifacts": [model_file, "metrics.json"],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    artifacts.finalize(out_dir, manifest_path, verbose=verbose)

    log(f"Saved {out_dir / model_file}, metrics.json, manifest entry 'africa' · {time.time() - t0:.0f}s")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Model A (Inclusion Likelihood)")
    parser.add_argument("--model", choices=["africa", "global"], default="africa",
                        help="africa = Zindi (Steps 5-8); global = Findex 2025 (Step 13, train_global.py)")
    parser.add_argument("--data", type=Path, default=None, help="default: the processed file for --model")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--manifest", type=Path, default=None,
                        help="manifest to update (default: <out-dir>/manifest.json)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--quick", action="store_true", help="fewer trees and 3 folds, for a smoke test")
    parser.add_argument("--calibrate", action="store_true", help="no class weights + isotonic calibration")
    parser.add_argument("--bar-policy", choices=BAR_POLICIES, default="per_country",
                        help="one bankable_bar per country (default) or one overall bar")
    args = parser.parse_args()

    cfg = (Config.quick if args.quick else Config)(seed=args.seed, calibrate=args.calibrate,
                                                   bar_policy=args.bar_policy)
    if args.model == "global":
        from greenlend import train_global
        train_global.train(args.data or train_global.DEFAULT_DATA, args.out_dir, cfg, args.manifest)
    else:
        train(args.data or DEFAULT_DATA, args.out_dir, cfg, args.manifest)


if __name__ == "__main__":
    main()
