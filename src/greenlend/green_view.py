"""Step 14: data shaping for the green matrix and fairness views (no Streamlit here, so it's testable).

Used by app/components/green_matrix.py.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from greenlend.green import CONDITIONS, MONITOR, PARTNERS, PRIORITY

ART = Path(__file__).resolve().parents[2] / "artifacts"

# Position of each quadrant label in the 2x2 (x = green, y = finance gap)
QUADRANT_CORNERS = {
    PRIORITY: ("right", "top"),
    CONDITIONS: ("left", "top"),
    PARTNERS: ("right", "bottom"),
    MONITOR: ("left", "bottom"),
}
QUADRANT_COLORS = {PRIORITY: "#2e7d32", CONDITIONS: "#f9a825", PARTNERS: "#1565c0", MONITOR: "#9e9e9e"}

FAIRNESS_DIMENSIONS = {"gender": "Gender", "location": "Location", "gender_x_location": "Gender × location",
                       "country": "Country"}


def load_green(art: Path = ART) -> tuple[pd.DataFrame | None, dict | None]:
    """(green_matrix_country table, green_checks dict); None for whichever is missing."""
    art = Path(art)
    p, c = art / "green_matrix_country.parquet", art / "green_checks.json"
    table = pd.read_parquet(p) if p.exists() else None
    checks = json.loads(c.read_text()) if c.exists() else None
    return table, checks


def headline(checks: dict | None) -> str | None:
    """Voting-blurb sentence for Y%."""
    if not checks or checks.get("y_share") is None:
        return None
    n = len(checks.get("countries", {})) or None
    where = f" across {n} African countries" if n else ""
    return (f"{checks['y_share']:.0%} of firms{where} are a priority for green lending: "
            "they struggle to get finance but already use green practices.")


# Short names for green_checks.json -> green_items_used (matched on the item's first word).
GREEN_ITEM_NAMES = {"ge7": "monitors CO2", "ge8d": "energy-saving measures",
                    "electricity": "electricity use per sale"}


def green_items_text(checks: dict | None) -> str:
    """'Green score uses 3 survey items (...)', read from the artifact so it never goes stale."""
    items = (checks or {}).get("green_items_used") or []
    names = [next((v for k, v in GREEN_ITEM_NAMES.items() if i.split()[0] == k), i) for i in items]
    return f"Green score uses {len(names)} survey items ({', '.join(names)})." if names else ""


def country_options(checks: dict | None) -> list[str]:
    """Countries with a per-country Y%, highest first."""
    per = (checks or {}).get("countries") or {}
    return sorted(per, key=lambda c: per[c].get("y_share") or 0, reverse=True)


def country_headline(checks: dict | None, country: str) -> str | None:
    """'17% of Kenya's firms are a priority for green lending (1,024 firms surveyed, 2025).'"""
    c = ((checks or {}).get("countries") or {}).get(country)
    if not c or c.get("y_share") is None:
        return None
    return (f"{c['y_share']:.0%} of {country}'s firms are a priority for green lending "
            f"({c['n_firms']:,} firms surveyed, {c['survey_year']}).")


def share_long(table: pd.DataFrame) -> pd.DataFrame:
    """One row per country x quadrant, share in %, for the stacked bar."""
    wide = firm_share_table(table).drop(columns=["Firms surveyed"])
    order = chart_frame(table)["country"].tolist()            # most priority first
    out = wide.melt(id_vars="Country", var_name="Quadrant", value_name="Share of firms %")
    out["Country"] = pd.Categorical(out["Country"], categories=order, ordered=True)
    return out.sort_values(["Country", "Quadrant"]).reset_index(drop=True)


def axis_splits(table: pd.DataFrame) -> tuple[float, float]:
    """Median lines for the country-level chart (same rule as green.assign_quadrant)."""
    return float(table["green_score"].median()), float(table["finance_gap"].median())


def chart_frame(table: pd.DataFrame) -> pd.DataFrame:
    """Columns the scatter needs, with readable % columns for hover."""
    out = table.copy()
    out["priority_pct"] = (out["share_priority_firms"] * 100).round(1)
    out["label"] = out["country"] + " (" + out["priority_pct"].map("{:.0f}%".format) + ")"
    return out.sort_values("share_priority_firms", ascending=False).reset_index(drop=True)


def firm_share_table(table: pd.DataFrame) -> pd.DataFrame:
    """Per-country share of firms in each quadrant, as % for display."""
    cols = {"share_priority_firms": PRIORITY, "share_conditions_firms": CONDITIONS,
            "share_partners_firms": PARTNERS, "share_monitor_firms": MONITOR}
    present = {k: v for k, v in cols.items() if k in table.columns}
    out = table[["country", "n_firms", *present]].rename(columns=present).copy()
    for v in present.values():
        out[v] = (out[v] * 100).round(1)
    return out.rename(columns={"country": "Country", "n_firms": "Firms surveyed"})


def fairness_rows(metrics: dict, key: str = "fairness_at_bankable_bar") -> pd.DataFrame:
    """Flatten metrics.json fairness into one row per group, values in %."""
    rows = []
    for dim, block in (metrics.get(key) or {}).items():
        for group, g in (block.get("groups") or {}).items():
            rows.append({
                "Dimension": FAIRNESS_DIMENSIONS.get(dim, dim),
                "Group": group,
                "People": g.get("n"),
                "Flag rate %": _pct(g.get("flag_rate")),
                "Recall %": _pct(g.get("recall")),
                "Precision %": _pct(g.get("precision")),
                "Unbanked who look bankable %": _pct(g.get("x_pct_unbanked_look_bankable")),
                "Recall gap (pts)": _pct(block.get("recall_gap")),
                "Gap > 10 pts": bool(block.get("flagged")),
            })
    return pd.DataFrame(rows)


def _pct(x):
    return None if x is None else round(float(x) * 100, 1)
