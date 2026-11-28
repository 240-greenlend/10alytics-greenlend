"""GreenLendService: all serving logic, no web code.

Both the FastAPI wrapper (api.py, Step 9) and the Streamlit UI fallback
("Local mode", Step 10) import this module, so they always give the same
answer. The contract is docs/api_contract.md; keep the two in sync.

What is real today and what is a stub (see `health()["stubs"]`):
- score()    REAL: model_a_africa.joblib + bankable_bar from metrics.json
- explain()  STUB until Step 7: real score + product rule, placeholder reasons
- cohorts()  REAL from artifacts/priority_cohorts.parquet (Step 6); falls back to
             3 stub rows only if that file is missing
- presets()  REAL: hand-made profiles from presets.py
- health()   REAL

When Step 6/7 land, only the bodies change. Signatures and return shapes stay.

Every value returned is a plain Python type (no numpy scalars, no NaN), so
FastAPI and json.dumps can serialise it with or without a response_model.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import json
import math
import numbers
import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from greenlend import schemas
from greenlend.explain import suggest_product
from greenlend.presets import PRESETS

DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[2] / "artifacts"
MODEL_FILE = "model_a_africa.joblib"
METRICS_FILE = "metrics.json"
COHORTS_FILE = "priority_cohorts.parquet"

ZINDI_SOURCE = "zindi_financial_inclusion_africa"
STUB_SOURCE = "stub_example"  # rows invented for development, never real data
COUNTRY_CODE = {"Kenya": "KE", "Rwanda": "RW", "Tanzania": "TZ", "Uganda": "UG"}  # for cohort_id

SEGMENT_HIGH = "underserved_likely"
SEGMENT_LOW = "low"

COHORT_COLUMNS = [
    "cohort_id", "country", "location_type", "cellphone_access", "job_type", "n_unbanked",
    "share_look_bankable", "avg_score", "suggested_product", "representative_profile", "data_source",
]
SHARE_COLUMNS = ["share_look_bankable", "avg_score"]  # always 0–1; the UI formats them


class InvalidProfileError(ValueError):
    """The profile has a missing field, an unknown category or an out-of-range number."""


class UnknownModelError(ValueError):
    """The requested model ("global") has no artifact yet."""


class ArtifactError(ValueError):
    """An artifact file breaks the contract (missing column, wrong scale)."""


# --- Type helpers ---------------------------------------------------------------

def to_builtin(obj: Any) -> Any:
    """Recursively convert numpy/pandas scalars to Python types; NaN/inf → None."""
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, np.ndarray)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is pd.NA or obj is pd.NaT:
        return None
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def _is_number(value: Any) -> bool:
    """True for int/float and numpy numbers; False for bool, strings, None, NaN."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
        return False
    return math.isfinite(float(value))


# --- Input checks (same rules as the API's Pydantic ProfileIn) --------------

def validate_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Return a clean copy with exactly the model features, or raise InvalidProfileError.

    Accepts numpy scalars (e.g. a row from a DataFrame: np.int64, np.str_).
    Extra keys are stripped on purpose, including gender_of_respondent: gender is
    audit-only and never reaches the model. (Defence in depth: the API already
    rejects gender with 422; the core strips it in case a caller skips the API,
    e.g. the UI in local mode.)
    """
    errors: list[str] = []
    clean: dict[str, Any] = {}
    for col, allowed in schemas.CATEGORIES.items():
        value = profile.get(col)
        if not isinstance(value, str) or value not in allowed:
            errors.append(f"{col}={value!r} is not one of {allowed}")
        else:
            clean[col] = str(value)
    for col, (lo, hi) in {"age_of_respondent": schemas.AGE_RANGE,
                          "household_size": schemas.HOUSEHOLD_RANGE}.items():
        value = profile.get(col)
        if not _is_number(value) or not lo <= value <= hi or int(value) != value:
            errors.append(f"{col}={value!r} must be a whole number in [{lo}, {hi}]")
        else:
            clean[col] = int(value)
    if errors:
        raise InvalidProfileError("; ".join(errors))
    return {k: clean[k] for k in schemas.MODEL_FEATURES}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --- Cohorts --------------------------------------------------------------------

def _stub_cohorts() -> list[dict[str, Any]]:
    """Invented rows until Step 6 writes priority_cohorts.parquet."""
    rows = []
    for preset, n, share, avg in [(PRESETS[0], 140, 0.21, 0.55),
                                  (PRESETS[3], 85, 0.08, 0.38),
                                  (PRESETS[1], 310, 0.01, 0.12)]:
        p = preset["profile"]
        rows.append({
            "cohort_id": "-".join([COUNTRY_CODE[p["country"]], p["location_type"], p["cellphone_access"],
                                   p["job_type"].replace(" ", "_")]),
            "country": p["country"], "location_type": p["location_type"],
            "cellphone_access": p["cellphone_access"], "job_type": p["job_type"],
            "n_unbanked": n, "share_look_bankable": share, "avg_score": avg,
            "suggested_product": suggest_product(p),
            "representative_profile": dict(p),
            "data_source": STUB_SOURCE,
        })
    return rows


def load_cohorts(path: Path) -> list[dict[str, Any]]:
    """Read priority_cohorts.parquet and enforce the contract, so a scale or
    schema mistake in Step 6 fails at startup instead of showing "3800%" in the UI."""
    df = pd.read_parquet(path)
    missing = [c for c in COHORT_COLUMNS if c not in df.columns]
    if missing:
        raise ArtifactError(f"{path.name}: missing columns {missing}")
    for col in SHARE_COLUMNS:
        bad = df[col].isna() | (df[col] < 0) | (df[col] > 1)
        if bad.any():
            raise ArtifactError(f"{path.name}: {col} must be a share in [0, 1] (not a percentage); "
                                f"bad values: {df.loc[bad, col].head(3).tolist()}")
    if (df["n_unbanked"] < 20).any():
        raise ArtifactError(f"{path.name}: cohorts with n_unbanked < 20 must be suppressed")
    df["representative_profile"] = df["representative_profile"].map(json.loads)
    return to_builtin(df[COHORT_COLUMNS].to_dict("records"))


class GreenLendService:
    def __init__(self, artifact_dir: str | Path | None = None):
        self.artifact_dir = Path(artifact_dir or os.environ.get("ARTIFACT_DIR") or DEFAULT_ARTIFACT_DIR)
        model_path = self.artifact_dir / MODEL_FILE
        metrics_path = self.artifact_dir / METRICS_FILE
        cohort_path = self.artifact_dir / COHORTS_FILE

        self.models = {"africa": joblib.load(model_path)}
        self.metrics = json.loads(metrics_path.read_text())
        # bankable_bar must come from the same training run as the deployed model;
        # train_a.py records where it came from and checks it (bankable_bar_check).
        # bar_policy "per_country" (default since 2026-11-28): each country has its own bar.
        self.bar_policy: str = self.metrics.get("bar_policy", "global")
        self.bankable_bar: float = float(self.metrics["bankable_bar"])  # overall (reference if per_country)
        self.bankable_bar_by_country: dict[str, float] = {
            c: float(v) for c, v in self.metrics.get("bankable_bar_by_country", {}).items()}
        self.bankable_bar_source: str = self.metrics.get("bankable_bar_source", "unknown")
        self.model_versions = {"africa": self.metrics["model_version"]}

        self.stubs: list[str] = ["explain"]  # Step 7 removes this
        if cohort_path.exists():
            self._cohorts = load_cohorts(cohort_path)
        else:
            self._cohorts = _stub_cohorts()
            self.stubs.append("cohorts")

        # Hash every artifact that changes an answer, so /health changes when any of them does.
        self.artifact_hashes = {p.name: _sha256(p) for p in (model_path, metrics_path, cohort_path)
                                if p.exists()}
        combined = "\n".join(f"{name}:{h}" for name, h in sorted(self.artifact_hashes.items()))
        self.artifact_hash = hashlib.sha256(combined.encode()).hexdigest()

    # -- helpers --------------------------------------------------------------
    def bar_for(self, country: str) -> float:
        """The operating bar for this person: their country's bar, or the overall bar."""
        if self.bar_policy == "per_country":
            return self.bankable_bar_by_country.get(country, self.bankable_bar)
        return self.bankable_bar

    def _model(self, model: str):
        if model not in self.models:
            raise UnknownModelError(f"model {model!r} is not available; available: {sorted(self.models)}")
        return self.models[model]

    # -- public methods (docs/api_contract.md) --------------------------------
    def score(self, profile: dict[str, Any], model: str = "africa") -> dict[str, Any]:
        pipe = self._model(model)
        clean = validate_profile(profile)
        s = float(pipe.predict_proba(pd.DataFrame([clean])[schemas.MODEL_FEATURES])[0, 1])
        bar = self.bar_for(clean["country"])
        return {
            "inclusion_score": round(s, 4),
            "score_type": "ranking_score",
            "segment": SEGMENT_HIGH if s >= bar else SEGMENT_LOW,
            "bankable_bar": round(bar, 4),
            "bar_policy": self.bar_policy,
            "model": model,
            "model_version": self.model_versions[model],
            "data_source": ZINDI_SOURCE,
        }

    def explain(self, profile: dict[str, Any], model: str = "africa") -> dict[str, Any]:
        result = self.score(profile, model)
        clean = validate_profile(profile)
        product = suggest_product(clean)
        # STUB (Step 7): replace with SHAP top-3 positives / negatives.
        positives = [{"feature": "cellphone_access", "value": clean["cellphone_access"],
                      "phrase": "[placeholder: SHAP reason, Step 7]", "impact": 0.0}]
        negatives = [{"feature": "education_level", "value": clean["education_level"],
                      "phrase": "[placeholder: SHAP barrier, Step 7]", "impact": 0.0}]
        text = (f"[Placeholder explanation until Step 7] Inclusion score "
                f"{result['inclusion_score'] * 100:.0f}/100. Suggested product: {product}.")
        return {**result, "positives": positives, "negatives": negatives, "text": text,
                "suggested_product": product, "source": "stub"}

    def cohorts(self, country: str | None = None, location: str | None = None,
                phone: str | None = None, job: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        rows = [r for r in self._cohorts
                if (country is None or r["country"] == country)
                and (location is None or r["location_type"] == location)
                and (phone is None or r["cellphone_access"] == phone)
                and (job is None or r["job_type"] == job)]
        rows.sort(key=lambda r: r["share_look_bankable"] * r["n_unbanked"], reverse=True)
        return copy.deepcopy(rows[:max(0, int(limit))])

    def presets(self) -> list[dict[str, Any]]:
        return copy.deepcopy(PRESETS)

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "model_versions": dict(self.model_versions),
            "artifact_hash": self.artifact_hash,
            "artifacts": dict(self.artifact_hashes),
            "bankable_bar": round(self.bankable_bar, 4),
            "bankable_bar_by_country": {c: round(v, 4) for c, v in self.bankable_bar_by_country.items()},
            "bar_policy": self.bar_policy,
            "bankable_bar_source": self.bankable_bar_source,
            "stubs": list(self.stubs),
        }


@functools.lru_cache
def get_service() -> GreenLendService:
    """One shared instance per process (loads the model once)."""
    return GreenLendService()
