"""Step 13: Model A-Global, trained on Global Findex 2025 (140 economies).

Same recipe as train_a.py (Model A Africa), adapted to a weighted survey:
1. 20% hold-out (stratified on account × region).
2. 5-fold CV of LogReg vs LightGBM, fitted with the survey weight `wgt`
   (`model__sample_weight`) and scored with weighted metrics.
3. Winner by mean CV PR-AUC; hold-out metrics overall, per `regionwb` and for
   Kenya / Tanzania / Uganda.
4. Final model refit on all rows → artifacts/model_a_global.joblib.
5. Kenya driver comparison: share of mean |SHAP| per shared concept, Kenya rows
   in Zindi (Model A Africa, 2016–18) vs Findex (A-Global, 2024) →
   docs/kenya_driver_comparison.png.
6. Bankable bar per economy: weighted median out-of-fold score of account holders
   (same operating point as Model A Africa), so the service can serve model="global".
7. artifacts/metrics_global.json (a separate file, so Model A Africa's
   metrics.json and `make verify` are untouched) + manifest entry "global".

Usage:
    python -m greenlend.train_a --model global          # or: make train-global
    python -m greenlend.train_a --model global --quick  # smoke run
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from greenlend import artifacts, schemas
from greenlend.explain import Explainer
from greenlend.train_a import DEFAULT_OUT, ROOT, Config, _fresh, _git_commit, build_models

DEFAULT_DATA = ROOT / "data" / "processed" / "findex_clean.parquet"
ZINDI_DATA = ROOT / "data" / "processed" / "zindi_clean.parquet"
CHART = ROOT / "docs" / "kenya_driver_comparison.png"
TRAIN_FILE = "dataset/findex_microdata_2025_labelled_update112425.csv"
MODEL_FILE = "model_a_global.joblib"
METRICS_FILE = "metrics_global.json"
FOCUS_ECONOMIES = ["KEN", "TZA", "UGA"]  # Model A countries in Findex 2025 (Rwanda isn't surveyed)
FEATURES = schemas.GLOBAL_FEATURES


# --- weighted metrics ---------------------------------------------------------------

def weighted_recall_at_k(y: np.ndarray, s: np.ndarray, w: np.ndarray, k: float) -> float:
    """Weighted share of positives found in the top-k (by weight) of scores."""
    order = np.argsort(-s, kind="stable")
    cum = np.cumsum(w[order])
    top = order[: int(np.searchsorted(cum, k * cum[-1]) + 1)]
    return float((w[top] * y[top]).sum() / max(1e-12, (w * y).sum()))


def metrics(y: np.ndarray, s: np.ndarray, w: np.ndarray, k: float) -> dict:
    out = {"n": int(len(y)), "base_rate": float(np.average(y, weights=w))}
    if y.min() == y.max():
        return {**out, "pr_auc": None, "roc_auc": None, f"recall_at_{int(k * 100)}": None}
    return {**out,
            "pr_auc": float(average_precision_score(y, s, sample_weight=w)),
            "roc_auc": float(roc_auc_score(y, s, sample_weight=w)),
            f"recall_at_{int(k * 100)}": weighted_recall_at_k(y, s, w, k)}


def _fit(pipe, X, y, w):
    return _fresh(pipe).fit(X, y, model__sample_weight=w)


def cross_validate(pipe, X, y, w, strata, cfg: Config, oof_out: np.ndarray | None = None) -> dict:
    """Weighted CV summary. If `oof_out` is given, it is filled with the out-of-fold scores."""
    cv = StratifiedKFold(n_splits=cfg.n_splits, shuffle=True, random_state=cfg.seed)
    folds = []
    for tr, va in cv.split(X, strata):
        m = _fit(pipe, X.iloc[tr], y[tr], w[tr])
        s = m.predict_proba(X.iloc[va])[:, 1]
        if oof_out is not None:
            oof_out[va] = s
        folds.append(metrics(y[va], s, w[va], cfg.top_k))
    keys = ["pr_auc", "roc_auc", f"recall_at_{int(cfg.top_k * 100)}"]
    return {k: {"mean": float(np.mean([f[k] for f in folds])), "std": float(np.std([f[k] for f in folds])),
                "folds": [float(f[k]) for f in folds]} for k in keys}


# --- bankable bar (same definition as Model A Africa, but survey-weighted) -------------

def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Weighted quantile: the smallest value whose cumulative weight reaches q of the total."""
    order = np.argsort(values, kind="stable")
    v, cw = values[order], np.cumsum(weights[order])
    return float(v[min(len(v) - 1, int(np.searchsorted(cw, q * cw[-1])))])


def compute_bars(oof: np.ndarray, y: np.ndarray, w: np.ndarray, economies: np.ndarray,
                 q: float = 0.5) -> dict:
    """Weighted median OOF score of account holders: overall and per economy.

    Same operating point as Model A Africa (train_a.compute_bars), per economy instead of
    per country, with the survey weight. Every economy has account holders in Findex 2025;
    one without would use the overall bar (service.bar_for)."""
    holders = y == 1
    by_economy = {}
    for e in sorted(set(economies)):
        m = holders & (economies == e)
        if m.any():
            by_economy[str(e)] = round(weighted_quantile(oof[m], w[m], q), 4)
    return {"global": round(weighted_quantile(oof[holders], w[holders], q), 4), "by_economy": by_economy}


# --- Kenya driver comparison -----------------------------------------------------------

def driver_shares(explainer: Explainer, X: pd.DataFrame, concepts: dict[str, str]) -> dict[str, float]:
    """Share of mean |SHAP| per concept (country/economy excluded: constant context)."""
    c = explainer.contributions(X).abs().mean()
    by_concept = c[list(concepts)].groupby(pd.Series(concepts)).sum()
    return {k: float(v) for k, v in (by_concept / by_concept.sum()).sort_values(ascending=False).items()}


def kenya_comparison(global_pipe, findex: pd.DataFrame, out_dir: Path, zindi_path: Path = ZINDI_DATA) -> dict | None:
    africa_path = Path(out_dir) / "model_a_africa.joblib"
    if not africa_path.exists():
        africa_path = DEFAULT_OUT / "model_a_africa.joblib"
    if not (africa_path.exists() and Path(zindi_path).exists()):
        return None
    zindi = pd.read_parquet(zindi_path)
    zk = zindi[zindi["country"] == "Kenya"]
    fk = findex[findex["economy"] == "KEN"]
    if zk.empty or fk.empty:
        return None
    africa = driver_shares(Explainer(joblib.load(africa_path)), zk, schemas.CONCEPTS_AFRICA)
    glob = driver_shares(Explainer(global_pipe, FEATURES), fk, schemas.CONCEPTS_GLOBAL)
    return {
        "zindi_kenya": {"n": int(len(zk)), "survey_years": "2016–2018",
                        "account_rate": float(zk[schemas.TARGET].mean()), "driver_share": africa},
        "findex_kenya": {"n": int(len(fk)), "survey_year": 2024,
                         "account_rate_weighted": float(np.average(fk[schemas.GLOBAL_TARGET], weights=fk["wgt"])),
                         "driver_share": glob},
        "method": "share of mean |SHAP| (log-odds) per concept over Kenya rows; country/economy excluded",
    }


def plot_comparison(comp: dict, path: Path = CHART) -> Path | None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:  # matplotlib is a dev dependency
        return None
    a, g = comp["zindi_kenya"]["driver_share"], comp["findex_kenya"]["driver_share"]
    concepts = sorted(set(a) | set(g), key=lambda c: -(a.get(c, 0) + g.get(c, 0)))[::-1]
    yy = np.arange(len(concepts))
    h = 0.38
    colors = {"zindi": "#2D6CDF", "findex": "#E07B39"}
    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=200)
    bars_a = ax.barh(yy + h / 2, [a.get(c, 0) for c in concepts], h - 0.04, color=colors["zindi"],
                     label=f"Zindi 2016–18 (Model A Africa) · account rate {comp['zindi_kenya']['account_rate']:.0%}")
    bars_g = ax.barh(yy - h / 2, [g.get(c, 0) for c in concepts], h - 0.04, color=colors["findex"],
                     label=f"Findex 2024 (A-Global) · account rate {comp['findex_kenya']['account_rate_weighted']:.0%}")
    for bars in (bars_a, bars_g):
        for b in bars:
            if b.get_width() > 0:
                ax.text(b.get_width() + 0.006, b.get_y() + b.get_height() / 2, f"{b.get_width():.0%}",
                        va="center", fontsize=8, color="#333333")
    ax.set_yticks(yy, concepts, fontsize=9)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_xlabel("Share of the model's attention (mean |SHAP|), Kenya respondents", fontsize=9)
    ax.grid(axis="x", color="#e5e5e5", zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    fig.suptitle("Kenya: what drives the inclusion score, 2016–18 vs 2024", x=0.02, ha="left", fontsize=12)
    fig.text(0.02, 0.005, "Country excluded (constant context). Concepts are harmonised; 'Zindi only' and "
             "'Findex only' have no counterpart.", fontsize=7, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


# --- main --------------------------------------------------------------------------------

def train(data_path: Path = DEFAULT_DATA, out_dir: Path = DEFAULT_OUT, cfg: Config | None = None,
          manifest_path: Path | None = None, verbose: bool = True, chart_path: Path | None = CHART) -> dict:
    cfg = cfg or Config()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(manifest_path) if manifest_path else out_dir / "manifest.json"
    log = print if verbose else (lambda *a, **k: None)
    t0 = time.time()
    if not Path(data_path).exists():
        raise FileNotFoundError(f"{data_path} not found. Run `make etl-findex` first.")

    df = pd.read_parquet(data_path)
    X, y = df[FEATURES], df[schemas.GLOBAL_TARGET].to_numpy()
    w = (df["wgt"] / df["wgt"].mean()).to_numpy()
    strata = df[schemas.GLOBAL_TARGET].astype(str) + "_" + df["region"]
    pos_weight = float((y == 0).sum() / (y == 1).sum())
    k = f"recall_at_{int(cfg.top_k * 100)}"

    idx_tr, idx_ho = train_test_split(np.arange(len(df)), test_size=cfg.test_size, stratify=strata,
                                      random_state=cfg.seed)
    log(f"Findex: {len(df):,} rows · {df['economy'].nunique()} economies · weighted account rate "
        f"{np.average(y, weights=w):.1%} · train {len(idx_tr):,} / hold-out {len(idx_ho):,}")

    models = build_models(pos_weight, cfg, cat=schemas.GLOBAL_CAT_FEATURES, num=schemas.GLOBAL_NUM_FEATURES)
    cv, oof = {}, {}
    for name, pipe in models.items():
        oof[name] = np.full(len(idx_tr), np.nan)
        cv[name] = cross_validate(pipe, X.iloc[idx_tr], y[idx_tr], w[idx_tr], strata.iloc[idx_tr], cfg,
                                  oof_out=oof[name])
        log(f"CV {name:<7} PR-AUC {cv[name]['pr_auc']['mean']:.3f} ± {cv[name]['pr_auc']['std']:.3f} · "
            f"ROC-AUC {cv[name]['roc_auc']['mean']:.3f} · {k} {cv[name][k]['mean']:.3f} (weighted)")
    winner = max(cv, key=lambda n: cv[n]["pr_auc"]["mean"])
    bars = compute_bars(oof[winner], y[idx_tr], w[idx_tr], df["economy"].to_numpy()[idx_tr])
    log(f"Bankable bar (weighted median OOF score of account holders): overall {bars['global']:.4f} · "
        + " · ".join(f"{e} {bars['by_economy'][e]:.4f}" for e in FOCUS_ECONOMIES if e in bars["by_economy"]))

    fitted = {n: _fit(p, X.iloc[idx_tr], y[idx_tr], w[idx_tr]) for n, p in models.items()}
    s_ho = {n: m.predict_proba(X.iloc[idx_ho])[:, 1] for n, m in fitted.items()}
    y_ho, w_ho, df_ho = y[idx_ho], w[idx_ho], df.iloc[idx_ho]
    holdout = {n: metrics(y_ho, s, w_ho, cfg.top_k) for n, s in s_ho.items()}
    by_region = {r: metrics(y_ho[m], s_ho[winner][m], w_ho[m], cfg.top_k)
                 for r in sorted(df_ho["region"].unique()) for m in [(df_ho["region"] == r).to_numpy()]}
    by_economy = {e: metrics(y_ho[m], s_ho[winner][m], w_ho[m], cfg.top_k)
                  for e in FOCUS_ECONOMIES for m in [(df_ho["economy"] == e).to_numpy()] if m.any()}
    h = holdout[winner]
    log(f"Winner: {winner} · hold-out PR-AUC {h['pr_auc']:.3f} (base {h['base_rate']:.3f}) · "
        f"ROC-AUC {h['roc_auc']:.3f} · {k} {h[k]:.3f}")
    for e, v in by_economy.items():
        log(f"  {e}: n {v['n']} · base {v['base_rate']:.1%} · ROC-AUC "
            f"{v['roc_auc'] if v['roc_auc'] is None else round(v['roc_auc'], 3)}")

    final = _fit(models[winner], X, y, w)
    joblib.dump(final, out_dir / MODEL_FILE)

    comparison = kenya_comparison(final, df, out_dir)
    chart = None
    if comparison and chart_path is not None:
        # Experiments (--out-dir elsewhere) keep their chart next to their artifacts.
        target = Path(chart_path) if out_dir.resolve() == DEFAULT_OUT.resolve() else out_dir / Path(chart_path).name
        chart = plot_comparison(comparison, target)
        log("Kenya drivers (share of mean |SHAP|): Zindi "
            + ", ".join(f"{c} {v:.0%}" for c, v in list(comparison["zindi_kenya"]["driver_share"].items())[:3])
            + " | Findex " + ", ".join(f"{c} {v:.0%}" for c, v in
                                      list(comparison["findex_kenya"]["driver_share"].items())[:3]))

    version = f"global-{date.today().isoformat()}-{_git_commit() or 'nogit'}"
    out = {
        "model_version": version,
        "score_type": "inclusion_score_uncalibrated",
        "data_source": "worldbank_findex_2025_microdata",
        "winner": winner,
        "features": FEATURES,
        "audit_only": ["gender"],
        "weighted": True,
        "config": cfg.__dict__,
        "n_rows": {"all": int(len(df)), "train_cv": int(len(idx_tr)), "holdout": int(len(idx_ho)),
                   "economies": int(df["economy"].nunique())},
        "cv": cv,
        "holdout": h,
        "recall_at_k_note": f"with a {h['base_rate']:.0%} base rate the best possible {k} is "
                            f"{min(1.0, cfg.top_k / h['base_rate']):.3f}; PR-AUC / ROC-AUC are the useful metrics",
        "holdout_baseline_logreg": holdout.get("logreg") if winner != "logreg" else None,
        "holdout_by_region": by_region,
        "holdout_by_economy": by_economy,
        "kenya_driver_comparison": comparison,
        "kenya_chart": (str(chart.relative_to(ROOT)) if chart.is_relative_to(ROOT) else str(chart)) if chart else None,
        "final_model_fit_on": "all rows, weighted by wgt",
        # Served by /score and /explain with model="global" (Step 13 item 5).
        "bar_policy": "per_country",
        "bankable_bar": bars["global"],
        "bankable_bar_by_economy": bars["by_economy"],
        "bankable_bar_definition": "weighted (wgt) median out-of-fold score of account holders "
                                   f"(train {1 - cfg.test_size:.0%}, {cfg.n_splits}-fold CV of the winner), "
                                   "per economy; 'bankable_bar' is the overall value.",
        "bankable_bar_source": f"oof_{cfg.n_splits}fold_weighted",
        "economies": {str(k): str(v) for k, v in
                      df.drop_duplicates("economy").set_index("economy")["economy_name"].sort_index().items()},
    }
    (out_dir / METRICS_FILE).write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")

    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"data": {}, "models": {}}
    manifest.setdefault("models", {})["global"] = {
        "model_version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "trained_on": [TRAIN_FILE],
        "trained_on_sha256": manifest.get("data", {}).get(TRAIN_FILE, {}).get("sha256"),
        "score_type": "inclusion_score_uncalibrated",
        "artifacts": [MODEL_FILE, METRICS_FILE],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    artifacts.finalize(out_dir, manifest_path, verbose=verbose)
    log(f"Saved {MODEL_FILE}, {METRICS_FILE}" + (f", {chart.name}" if chart else "") + f" · {time.time() - t0:.0f}s")
    return out
