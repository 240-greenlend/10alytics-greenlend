"""GreenLendService: all serving logic, no web code.

Both the FastAPI wrapper (api.py, Step 9) and the Streamlit UI fallback
("Local mode", Step 10) import this module, so they always give the same
answer. The contract is docs/api_contract.md; keep the two in sync.

What is real today and what is a stub (see `health()["stubs"]`):
- score()    REAL: model_a_africa.joblib + bankable_bar from metrics.json;
             model="global": model_a_global.joblib + per-economy bar from
             metrics_global.json (Step 13, loaded only if both files are present)
- explain()  REAL: SHAP top-3 reasons + template text + product rule (Step 7);
             optional Claude rewrite when LLM_ENABLED (Step 17, source "llm")
- economies() REAL: the 140 Findex economies A-Global accepts, with their bar
- cohorts()  REAL from artifacts/priority_cohorts.parquet (Step 6); falls back to
             3 stub rows only if that file is missing
- presets()  REAL: hand-made profiles from presets.py
- health()   REAL

Signatures and return shapes are fixed by the contract; only bodies change.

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
import warnings
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from greenlend import artifacts, llm, schemas
from greenlend.explain import Explainer, explain_rows, explain_rows_global, suggest_product
from greenlend.presets import PRESETS

DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[2] / "artifacts"
MODEL_FILE = "model_a_africa.joblib"
METRICS_FILE = "metrics.json"
COHORTS_FILE = "priority_cohorts.parquet"
GLOBAL_MODEL_FILE = "model_a_global.joblib"
GLOBAL_METRICS_FILE = "metrics_global.json"

ZINDI_SOURCE = "zindi_financial_inclusion_africa"
FINDEX_SOURCE = "worldbank_findex_2025_microdata"
DATA_SOURCES = {"africa": ZINDI_SOURCE, "global": FINDEX_SOURCE}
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
    """The requested model is not loaded (e.g. "global" without model_a_global.joblib)."""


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


def validate_global_profile(profile: dict[str, Any], economies: dict[str, str]) -> dict[str, Any]:
    """validate_profile() for A-Global: the 7 Findex features, or InvalidProfileError.

    `economy` must be one of the ISO3 codes the model was trained on (metrics_global.json).
    Extra keys are stripped, gender included, exactly as for Model A Africa."""
    errors: list[str] = []
    clean: dict[str, Any] = {}
    economy = profile.get("economy")
    if not isinstance(economy, str) or economy not in economies:
        errors.append(f"economy={economy!r} is not one of the {len(economies)} Findex 2025 ISO3 codes "
                      "(GET /economies)")
    else:
        clean["economy"] = str(economy)
    for col, allowed in schemas.GLOBAL_CATEGORIES.items():
        value = profile.get(col)
        if not isinstance(value, str) or value not in allowed:
            errors.append(f"{col}={value!r} is not one of {allowed}")
        else:
            clean[col] = str(value)
    lo, hi = schemas.GLOBAL_AGE_RANGE
    value = profile.get("age")
    if not _is_number(value) or not lo <= value <= hi or int(value) != value:
        errors.append(f"age={value!r} must be a whole number in [{lo}, {hi}]")
    else:
        clean["age"] = int(value)
    if errors:
        raise InvalidProfileError("; ".join(errors))
    return {k: clean[k] for k in schemas.GLOBAL_FEATURES}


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


LLM_PREBUILT_FILE = "llm/rewrites.json"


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

        # A-Global (Step 13): served only when its model and its per-economy bars exist.
        # Older metrics_global.json files (before item 5) have no bars, so it stays off.
        self.global_metrics: dict[str, Any] = {}
        self.economies: dict[str, str] = {}
        self.bankable_bar_by_economy: dict[str, float] = {}
        global_model_path = self.artifact_dir / GLOBAL_MODEL_FILE
        global_metrics_path = self.artifact_dir / GLOBAL_METRICS_FILE
        if global_model_path.exists() and global_metrics_path.exists():
            gm = json.loads(global_metrics_path.read_text())
            if gm.get("bankable_bar_by_economy") and gm.get("economies"):
                self.models["global"] = joblib.load(global_model_path)
                self.global_metrics = gm
                self.economies = dict(gm["economies"])
                self.bankable_bar_by_economy = {e: float(v) for e, v in gm["bankable_bar_by_economy"].items()}
                self.model_versions["global"] = gm["model_version"]

        # SHAP explainer rebuilt from the saved model at startup (no explainer file committed).
        features = {"africa": schemas.MODEL_FEATURES, "global": schemas.GLOBAL_FEATURES}
        self.explainers = {name: Explainer(pipe, features[name]) for name, pipe in self.models.items()}

        self.stubs: list[str] = []

        # The model is a pickle: it must run on the scikit-learn / LightGBM versions it was
        # saved with (requirements.txt pins them). Warn instead of crashing, so a demo
        # still starts; /health shows the mismatch.
        manifest_path = self.artifact_dir / artifacts.MANIFEST
        recorded = (json.loads(manifest_path.read_text()).get("environment", {})
                    if manifest_path.exists() else {})
        self.version_mismatches = artifacts.version_mismatches(recorded) if recorded else {}
        strict = {k: v for k, v in self.version_mismatches.items() if k in artifacts.STRICT_PACKAGES}
        if strict:
            warnings.warn(f"model was saved with different library versions {strict}; "
                          "install the pinned requirements.txt", RuntimeWarning, stacklevel=2)
        if cohort_path.exists():
            self._cohorts = load_cohorts(cohort_path)
        else:
            self._cohorts = _stub_cohorts()
            self.stubs.append("cohorts")

        # Step 17: reviewed, pre-built rewrites for presets / top cohorts (scripts/build_llm_cache.py).
        llm.load_prebuilt(self.artifact_dir / LLM_PREBUILT_FILE)

        # Hash every artifact that changes an answer, so /health changes when any of them does.
        served = [model_path, metrics_path, cohort_path]
        if "global" in self.models:
            served += [global_model_path, global_metrics_path]
        self.artifact_hashes = {p.name: _sha256(p) for p in served if p.exists()}
        combined = "\n".join(f"{name}:{h}" for name, h in sorted(self.artifact_hashes.items()))
        self.artifact_hash = hashlib.sha256(combined.encode()).hexdigest()

    # -- helpers --------------------------------------------------------------
    def bar_for(self, country: str, model: str = "africa") -> float:
        """The operating bar for this person: their country's bar, or the overall bar.
        For model="global", `country` is the ISO3 economy code."""
        if model == "global":
            return self.bankable_bar_by_economy.get(country, float(self.global_metrics["bankable_bar"]))
        if self.bar_policy == "per_country":
            return self.bankable_bar_by_country.get(country, self.bankable_bar)
        return self.bankable_bar

    def _clean(self, profile: dict[str, Any], model: str) -> tuple[dict[str, Any], list[str], str]:
        """(clean profile, feature order, the key that picks the bar) for this model."""
        if model == "global":
            return validate_global_profile(profile, self.economies), schemas.GLOBAL_FEATURES, "economy"
        return validate_profile(profile), schemas.MODEL_FEATURES, "country"

    def _model(self, model: str):
        if model not in self.models:
            raise UnknownModelError(f"model {model!r} is not available; available: {sorted(self.models)}")
        return self.models[model]

    # -- public methods (docs/api_contract.md) --------------------------------
    def score(self, profile: dict[str, Any], model: str = "africa") -> dict[str, Any]:
        pipe = self._model(model)
        clean, features, where = self._clean(profile, model)
        s = float(pipe.predict_proba(pd.DataFrame([clean])[features])[0, 1])
        bar = self.bar_for(clean[where], model)
        return {
            "inclusion_score": round(s, 4),
            "score_type": "ranking_score",
            "segment": SEGMENT_HIGH if s >= bar else SEGMENT_LOW,
            "bankable_bar": round(bar, 4),
            "bar_policy": self.global_metrics.get("bar_policy", "per_country") if model == "global" else self.bar_policy,
            "model": model,
            "model_version": self.model_versions[model],
            "data_source": DATA_SOURCES[model],
        }

    def explain(self, profile: dict[str, Any], model: str = "africa") -> dict[str, Any]:
        result = self.score(profile, model)
        clean, _, _ = self._clean(profile, model)
        if model == "global":
            detail = explain_rows_global(self.explainers[model], pd.DataFrame([clean]), [result["inclusion_score"]],
                                         [result["bankable_bar"]], self.economies, result["bar_policy"])[0]
        else:
            detail = explain_rows(self.explainers[model], pd.DataFrame([clean]), [result["inclusion_score"]],
                                  [result["bankable_bar"]], self.bar_policy)[0]
        source = "template"
        # Step 17: optional rewrite, for both models. The template is always built first; any
        # LLM problem (off, timeout, error, guardrail) keeps it. Only the paragraph is sent.
        rewritten = llm.rewrite(detail["text"], detail["suggested_product"])
        if rewritten:
            detail["text"], source = rewritten, "llm"
        return to_builtin({**result, **detail, "source": source})

    def cohorts(self, country: str | None = None, location: str | None = None,
                phone: str | None = None, job: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        rows = [r for r in self._cohorts
                if (country is None or r["country"] == country)
                and (location is None or r["location_type"] == location)
                and (phone is None or r["cellphone_access"] == phone)
                and (job is None or r["job_type"] == job)]
        rows.sort(key=lambda r: r["share_look_bankable"] * r["n_unbanked"], reverse=True)
        return copy.deepcopy(rows[:max(0, int(limit))])

    def economies_list(self) -> list[dict[str, Any]]:
        """The economies model="global" accepts, sorted by name (empty if A-Global is not loaded)."""
        return sorted(({"economy": e, "name": n, "bankable_bar": round(self.bar_for(e, "global"), 4),
                        "data_source": FINDEX_SOURCE}
                       for e, n in self.economies.items()), key=lambda r: r["name"])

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
            "environment_ok": not any(k in artifacts.STRICT_PACKAGES for k in self.version_mismatches),
            "version_mismatches": {k: {"saved_with": a, "running": b}
                                   for k, (a, b) in self.version_mismatches.items()},
            "llm": llm.status(),
        }


@functools.lru_cache
def get_service() -> GreenLendService:
    """One shared instance per process (loads the model once)."""
    return GreenLendService()
