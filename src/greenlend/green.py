"""Step 12: Finance Gap Score, Green Score and the 2x2 green-lending matrix.

Implements PLAN.md section 2.5 once, for every level:
- level="firm"    -> Enterprise Surveys microdata (B-1), one row per firm
- level="country" -> published ES aggregates (B-2), one row per country

Input: a DataFrame that already has the component columns below, each scaled
to 0-1 (1 = more constrained / greener). Missing components are NaN.
Turning raw ES answers into components happens in the ETL (etl_es.py), because
ES variable codes must be verified per survey round. Helpers for the published
aggregates (`components_from_country_pct`) and for electricity intensity
(`elec_component`) are included here.

Output: the same rows plus finance_gap, green_score, n_fg_items, n_gs_items and
quadrant. Rows with too few items get NA scores and no quadrant.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Weights and rules (PLAN.md section 2.5)
# ---------------------------------------------------------------------------

FG_WEIGHTS: dict[str, float] = {
    "fg_obstacle": 0.35,   # access-to-finance obstacle 0-4 -> /4
    "fg_no_credit": 0.25,  # no line of credit or loan -> 1
    "fg_rejected": 0.25,   # rejected, or discouraged (didn't apply, not "no need") -> 1
    "fg_self_fin": 0.15,   # % working capital from internal funds / 100
}
GS_WEIGHTS: dict[str, float] = {
    "gs_climate": 0.30,    # ge8b: any climate-related measure in past 3 years -> 1
    "gs_target": 0.20,     # ge7b: none 0 / weaker 0.5 / strongest 1
    "gs_monitor": 0.20,    # monitors CO2 emissions -> 1
    "gs_energy": 0.20,     # energy-management measures / max possible
    "gs_elec": 0.10,       # electricity cost / sales, percentile in country x sector, inverted
}
FG_MIN_ITEMS = 3  # of 4
GS_MIN_ITEMS = 3  # of 5

# What the Enterprise Surveys rounds we have (2023 and 2025) ask in every country:
# ge7 (monitors CO2), ge8d (adopted energy-management measures) and electricity
# intensity (annual cost / sales: n2b in 2023, c32b x 12 in 2025, d2 sales).
# ge8b / ge7b (climate measures, CO2 targets) are not in these rounds. Reduced
# score, stated openly. Weights as PLAN.md section 2.5 (0.35 / 0.35 / 0.30).
ES_GS_WEIGHTS: dict[str, float] = {"gs_monitor": 0.35, "gs_energy": 0.35, "gs_elec": 0.30}
ES_GS_MIN_ITEMS = 2  # of 3

PRIORITY = "Priority for green lending"        # high gap, high green
CONDITIONS = "Support with conditions"         # high gap, low green
PARTNERS = "Sustainable partners"              # low gap, high green
MONITOR = "Monitor environmental risk"         # low gap, low green
QUADRANTS = (PRIORITY, CONDITIONS, PARTNERS, MONITOR)

LEVELS = ("firm", "country")
DATA_SOURCES = ("es_microdata", "es_aggregates", "synthetic_sample")


# ---------------------------------------------------------------------------
# Core scoring
# ---------------------------------------------------------------------------

def weighted_score(df: pd.DataFrame, weights: dict[str, float], min_items: int) -> tuple[pd.Series, pd.Series]:
    """Weighted mean over the components each row has; weights rescale over what's present.

    Returns (score, n_items). score is NaN when n_items < min_items.
    Components that are missing from the DataFrame entirely count as missing.
    """
    cols = list(weights)
    comp = df.reindex(columns=cols).astype(float)
    bad = ((comp < 0) | (comp > 1)).any()
    if bad.any():
        raise ValueError(f"components outside [0, 1]: {list(bad[bad].index)}")
    w = pd.Series(weights, dtype=float)
    present = comp.notna()
    w_present = present.mul(w, axis=1)
    total_w = w_present.sum(axis=1)
    score = comp.fillna(0).mul(w, axis=1).sum(axis=1) / total_w.replace(0, np.nan)
    n_items = present.sum(axis=1).astype(int)
    score = score.where(n_items >= min_items)
    return score, n_items


def weighted_median(values: pd.Series, weights: pd.Series | None = None) -> float:
    """Median of values (NaN ignored); survey-weighted if weights are given."""
    v = pd.Series(values, dtype=float)
    w = pd.Series(1.0, index=v.index) if weights is None else pd.Series(weights, index=v.index, dtype=float)
    keep = v.notna() & w.notna() & (w > 0)
    v, w = v[keep], w[keep]
    if v.empty:
        return float("nan")
    order = np.argsort(v.to_numpy(), kind="mergesort")
    v_sorted, w_sorted = v.to_numpy()[order], w.to_numpy()[order]
    cum = np.cumsum(w_sorted)
    half = cum[-1] / 2.0
    i = int(np.searchsorted(cum, half))
    if np.isclose(cum[i], half) and i + 1 < len(v_sorted):
        return float((v_sorted[i] + v_sorted[i + 1]) / 2.0)   # even split: average the two middle values
    return float(v_sorted[i])


def assign_quadrant(finance_gap: pd.Series, green_score: pd.Series,
                    weights: pd.Series | None = None) -> tuple[pd.Series, float, float]:
    """Split each axis at its (weighted) median. Strictly above the median counts as high.

    Strict, because ES answers are coarse: with two yes/no green items the median
    firm often scores 0, and ">= 0" would call every firm green. "> median" then
    means "adopted at least one green practice".

    Returns (quadrant, fg_median, gs_median). Rows with a NaN score get NaN.
    """
    both = finance_gap.notna() & green_score.notna()
    w = None if weights is None else weights[both]
    fg_med = weighted_median(finance_gap[both], w)
    gs_med = weighted_median(green_score[both], w)
    high_fg = finance_gap > fg_med
    high_gs = green_score > gs_med
    quad = pd.Series(np.select(
        [high_fg & high_gs, high_fg & ~high_gs, ~high_fg & high_gs],
        [PRIORITY, CONDITIONS, PARTNERS],
        default=MONITOR,
    ), index=finance_gap.index, dtype=object)
    return quad.where(both), fg_med, gs_med


@dataclass
class MatrixResult:
    table: pd.DataFrame            # input rows + scores + quadrant
    fg_median: float
    gs_median: float
    n_rows: int
    n_dropped: int                 # rows with too few items on either axis
    y_share: float                 # share (weighted) in PRIORITY, 0-1
    weights_used: dict = field(default_factory=dict)


def compute(df: pd.DataFrame, level: str, weight_col: str | None = None,
            fg_weights: dict[str, float] | None = None,
            gs_weights: dict[str, float] | None = None,
            fg_min_items: int = FG_MIN_ITEMS,
            gs_min_items: int = GS_MIN_ITEMS) -> MatrixResult:
    """Score every row, split into quadrants and compute Y%."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}")
    if "data_source" not in df.columns:
        raise ValueError("input needs a 'data_source' column")
    fg_w = fg_weights or FG_WEIGHTS
    gs_w = gs_weights or GS_WEIGHTS

    out = df.copy()
    out["finance_gap"], out["n_fg_items"] = weighted_score(out, fg_w, fg_min_items)
    out["green_score"], out["n_gs_items"] = weighted_score(out, gs_w, gs_min_items)
    w = out[weight_col].astype(float) if weight_col else None
    out["quadrant"], fg_med, gs_med = assign_quadrant(out["finance_gap"], out["green_score"], w)
    out["level"] = level

    scored = out["quadrant"].notna()
    return MatrixResult(
        table=out,
        fg_median=fg_med,
        gs_median=gs_med,
        n_rows=len(out),
        n_dropped=int((~scored).sum()),
        y_share=y_share(out, weight_col),
        weights_used={"finance_gap": dict(fg_w), "green_score": dict(gs_w),
                      "min_items": {"finance_gap": fg_min_items, "green_score": gs_min_items}},
    )


def y_share(table: pd.DataFrame, weight_col: str | None = None) -> float:
    """Y% = (weighted) share of scored rows in 'Priority for green lending', as 0-1."""
    scored = table["quadrant"].notna()
    if not scored.any():
        return float("nan")
    w = table.loc[scored, weight_col].astype(float) if weight_col else pd.Series(1.0, index=table.index[scored])
    is_priority = (table.loc[scored, "quadrant"] == PRIORITY).astype(float)
    return float((is_priority * w).sum() / w.sum())


# ---------------------------------------------------------------------------
# Robustness checks (shown in the model card)
# ---------------------------------------------------------------------------

def pc1_loadings(df: pd.DataFrame, weights: dict[str, float] | None = None) -> dict:
    """PC1 of the green components (mean-imputed, standardised).

    agrees_with_weights = every loading has the same sign (PC1 sign is arbitrary,
    so it is flipped to make the sum positive first).
    """
    from sklearn.decomposition import PCA

    cols = [c for c in (weights or GS_WEIGHTS) if c in df.columns and df[c].notna().sum() > 1]
    x = df[cols].astype(float)
    x = x.fillna(x.mean())
    std = x.std(ddof=0).replace(0, np.nan)
    keep = std.notna()
    x = ((x - x.mean()) / std).loc[:, keep]
    if x.shape[1] < 2 or len(x) < 3:
        return {"loadings": {}, "explained_variance": None, "agrees_with_weights": None,
                "note": "too few components or rows for PCA"}
    pca = PCA(n_components=1).fit(x.to_numpy())
    load = pca.components_[0]
    if load.sum() < 0:
        load = -load
    return {
        "loadings": {c: round(float(v), 3) for c, v in zip(x.columns, load)},
        "explained_variance": round(float(pca.explained_variance_ratio_[0]), 3),
        "agrees_with_weights": bool((load > 0).all()),
    }


def _renormalise(weights: dict[str, float], key: str, factor: float) -> dict[str, float]:
    w = dict(weights)
    w[key] *= factor
    total = sum(w.values())
    return {k: v / total for k, v in w.items()}


def _cfg(fg_weights=None, gs_weights=None, fg_min_items=FG_MIN_ITEMS, gs_min_items=GS_MIN_ITEMS) -> dict:
    return {"fg_weights": dict(fg_weights or FG_WEIGHTS), "gs_weights": dict(gs_weights or GS_WEIGHTS),
            "fg_min_items": fg_min_items, "gs_min_items": gs_min_items}


def sensitivity(df: pd.DataFrame, level: str, weight_col: str | None = None, **cfg) -> dict:
    """Move each weight by +/-20% (others rescaled). Report % of rows that switch quadrant.

    Target from PLAN.md: max switch share under 10%. With two equal green
    weights, moving one by 20% can't change a yes/no-based quadrant much; the
    finance side carries most of the test.
    """
    c = _cfg(**cfg)
    base_q = compute(df, level, weight_col, **c).table["quadrant"]
    runs = []
    for axis, wkey in (("finance_gap", "fg_weights"), ("green_score", "gs_weights")):
        for key in c[wkey]:
            for factor in (0.8, 1.2):
                c2 = dict(c, **{wkey: _renormalise(c[wkey], key, factor)})
                q = compute(df, level, weight_col, **c2).table["quadrant"]
                both = base_q.notna() & q.notna()
                switched = float((base_q[both] != q[both]).mean()) if both.any() else float("nan")
                runs.append({"axis": axis, "component": key, "factor": factor,
                             "share_switched": round(switched, 4)})
    vals = [r["share_switched"] for r in runs if not np.isnan(r["share_switched"])]
    max_switch = max(vals) if vals else float("nan")
    return {"runs": runs, "max_share_switched": max_switch, "under_10pct": bool(max_switch < 0.10)}


def equal_weights_y(df: pd.DataFrame, level: str, weight_col: str | None = None, **cfg) -> float:
    c = _cfg(**cfg)
    c["fg_weights"] = {k: 1.0 / len(c["fg_weights"]) for k in c["fg_weights"]}
    c["gs_weights"] = {k: 1.0 / len(c["gs_weights"]) for k in c["gs_weights"]}
    return compute(df, level, weight_col, **c).y_share


def run_checks(df: pd.DataFrame, level: str, weight_col: str | None = None, **cfg) -> dict:
    """Everything for artifacts/green_checks.json."""
    c = _cfg(**cfg)
    res = compute(df, level, weight_col, **c)
    return {
        "level": level,
        "data_source": sorted(df["data_source"].dropna().unique().tolist()),
        "n_rows": res.n_rows,
        "n_dropped_too_few_items": res.n_dropped,
        "fg_median": round(res.fg_median, 4),
        "gs_median": round(res.gs_median, 4),
        "y_share": round(res.y_share, 4),
        "y_share_equal_weights": round(equal_weights_y(df, level, weight_col, **c), 4),
        "pc1_green": pc1_loadings(res.table, c["gs_weights"]),
        "sensitivity": sensitivity(df, level, weight_col, **c),
        "weights": res.weights_used,
    }


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def components_from_country_pct(df: pd.DataFrame) -> pd.DataFrame:
    """B-2: turn published ES country percentages (0-100) into 0-1 components.

    Expected optional columns (rename the ES indicator names to these first):
      pct_finance_major_constraint   -> fg_obstacle
      pct_with_credit_line           -> fg_no_credit = (100 - x) / 100
      pct_loan_rejected_or_discouraged -> fg_rejected
      pct_wc_internal                -> fg_self_fin
      pct_climate_measures           -> gs_climate
      pct_co2_target                 -> gs_target
      pct_monitor_co2                -> gs_monitor
      pct_energy_mgmt                -> gs_energy
    Note: fg_obstacle at country level is "% of firms calling finance a major
    constraint", not the 0-4 severity used at firm level. Say so in the model card.
    """
    mapping = {
        "pct_finance_major_constraint": ("fg_obstacle", False),
        "pct_with_credit_line": ("fg_no_credit", True),
        "pct_loan_rejected_or_discouraged": ("fg_rejected", False),
        "pct_wc_internal": ("fg_self_fin", False),
        "pct_climate_measures": ("gs_climate", False),
        "pct_co2_target": ("gs_target", False),
        "pct_monitor_co2": ("gs_monitor", False),
        "pct_energy_mgmt": ("gs_energy", False),
    }
    out = df.copy()
    for src, (dst, invert) in mapping.items():
        if src in out.columns:
            x = out[src].astype(float)
            if ((x < 0) | (x > 100)).any():
                raise ValueError(f"{src}: values must be percentages 0-100")
            out[dst] = (100 - x) / 100 if invert else x / 100
    return out


def elec_component(df: pd.DataFrame, cost_col: str, sales_col: str,
                   group_cols: tuple[str, ...] = ("country", "sector")) -> pd.Series:
    """gs_elec: electricity cost / sales, percentile within country x sector, inverted.

    Lower intensity than peers -> closer to 1. NaN when cost or sales is missing or sales <= 0.
    """
    if cost_col not in df or sales_col not in df:
        return pd.Series(np.nan, index=df.index)
    cost = df[cost_col].astype(float)
    sales = df[sales_col].astype(float)
    ratio = (cost / sales).where((sales > 0) & cost.notna() & (cost >= 0))
    groups = [df[c] for c in group_cols if c in df.columns]
    pct = ratio.groupby(groups).rank(pct=True) if groups else ratio.rank(pct=True)
    return 1.0 - pct


# ---------------------------------------------------------------------------
# Committed output
# ---------------------------------------------------------------------------

MIN_FIRMS_PER_CELL = 20
COUNTRY_MATRIX_COLUMNS = ["country", "finance_gap", "green_score", "quadrant",
                          "n_fg_items", "n_gs_items", "data_source"]


def country_matrix(res: MatrixResult) -> pd.DataFrame:
    """B-2 output: one row per country -> artifacts/green_matrix_country.parquet."""
    t = res.table
    if (t["level"] != "country").any():
        raise ValueError("country_matrix expects a level='country' result")
    cols = [c for c in COUNTRY_MATRIX_COLUMNS + ["iso3"] if c in t.columns]
    return t.loc[t["quadrant"].notna(), cols].reset_index(drop=True)


def firm_summary(res: MatrixResult, weight_col: str | None = None,
                 by: tuple[str, ...] = ("country",)) -> pd.DataFrame:
    """B-1 output that is safe to commit: firms aggregated per country (x quadrant).

    Firm-level rows never leave the laptop (data policy). Cells with fewer than
    MIN_FIRMS_PER_CELL firms are dropped. Shares are survey-weighted if weight_col is given.
    """
    t = res.table[res.table["quadrant"].notna()].copy()
    t["_w"] = t[weight_col].astype(float) if weight_col else 1.0
    rows = []
    for keys, g in t.groupby(list(by)):
        keys = keys if isinstance(keys, tuple) else (keys,)
        if len(g) < MIN_FIRMS_PER_CELL:
            continue
        w = g["_w"]
        row = dict(zip(by, keys))
        row.update({
            "n_firms": int(len(g)),
            "finance_gap": float((g["finance_gap"] * w).sum() / w.sum()),
            "green_score": float((g["green_score"] * w).sum() / w.sum()),
        })
        for q in QUADRANTS:
            row["share_" + q.split()[0].lower()] = float(((g["quadrant"] == q) * w).sum() / w.sum())
        row["data_source"] = g["data_source"].iloc[0]
        rows.append(row)
    return pd.DataFrame(rows)
