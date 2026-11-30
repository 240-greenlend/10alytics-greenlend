"""Contract tests for greenlend.service (docs/api_contract.md).

These lock the return shapes Ramsey builds the API and UI against.
If one fails, update docs/api_contract.md and tell the API/UI owner.
"""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from greenlend import schemas
from greenlend.presets import PRESETS
from greenlend.service import (
    ArtifactError, GreenLendService, InvalidProfileError, UnknownModelError, get_service, load_cohorts,
    validate_profile,
)

SCORE_KEYS = {"inclusion_score", "score_type", "segment", "bankable_bar", "bar_policy", "model", "model_version",
              "data_source"}
EXPLAIN_KEYS = SCORE_KEYS | {"positives", "negatives", "text", "suggested_product", "source"}
REASON_KEYS = {"feature", "value", "phrase", "impact"}
COHORT_KEYS = {"cohort_id", "country", "location_type", "cellphone_access", "job_type", "n_unbanked",
               "share_look_bankable", "avg_score", "suggested_product", "representative_profile", "data_source"}
PROFILE = PRESETS[0]["profile"]


@pytest.fixture(scope="module")
def svc():
    try:
        return get_service()
    except FileNotFoundError:
        pytest.skip("artifacts missing: run `make train`")


def test_score_shape(svc):
    r = svc.score(PROFILE)
    assert set(r) == SCORE_KEYS
    assert 0 <= r["inclusion_score"] <= 1
    assert r["score_type"] == "ranking_score"
    assert r["segment"] in {"underserved_likely", "low"}
    assert r["segment"] == ("underserved_likely" if r["inclusion_score"] >= r["bankable_bar"] else "low")


def test_explain_shape(svc):
    r = svc.explain(PROFILE)
    assert set(r) == EXPLAIN_KEYS
    assert r["source"] in {"template", "llm", "stub"}
    for reason in r["positives"] + r["negatives"]:
        assert set(reason) == REASON_KEYS
    assert svc.score(PROFILE)["inclusion_score"] == r["inclusion_score"]


def test_presets_are_valid_profiles(svc):
    presets = svc.presets()
    assert 3 <= len(presets) <= 5
    for p in presets:
        assert {"id", "name", "story", "profile"} <= set(p)
        validate_profile(p["profile"])


def test_cohorts_shape_filters_and_size(svc):
    rows = svc.cohorts()
    assert rows
    for r in rows:
        assert set(r) >= COHORT_KEYS
        assert r["n_unbanked"] >= 20
        validate_profile(r["representative_profile"])
        svc.explain(r["representative_profile"])  # every cohort can be explained live
    country = rows[0]["country"]
    assert all(r["country"] == country for r in svc.cohorts(country=country))
    assert len(svc.cohorts(limit=1)) == 1
    reach = [r["share_look_bankable"] * r["n_unbanked"] for r in rows]
    assert reach == sorted(reach, reverse=True)


def test_health(svc):
    h = svc.health()
    assert h["status"] == "ok"
    assert "africa" in h["model_versions"]
    assert len(h["artifact_hash"]) == 64
    assert {"model_a_africa.joblib", "metrics.json"} <= set(h["artifacts"])
    assert h["bankable_bar_source"]
    assert set(h["stubs"]) <= {"explain", "cohorts"}
    assert h["environment_ok"] is True, h["version_mismatches"]


def test_gender_is_ignored(svc):
    a = svc.score(PROFILE)
    b = svc.score({**PROFILE, "gender_of_respondent": "Female"})
    assert a == b


@pytest.mark.parametrize("bad", [
    {"job_type": "Astronaut"},
    {"country": "Ghana"},
    {"age_of_respondent": 12},
    {"household_size": 2.5},
    {"age_of_respondent": "34"},
])
def test_invalid_profile_raises(svc, bad):
    with pytest.raises(InvalidProfileError):
        svc.score({**PROFILE, **bad})


def test_missing_field_raises(svc):
    p = dict(PROFILE)
    p.pop("education_level")
    with pytest.raises(InvalidProfileError):
        svc.score(p)


def test_unknown_model_raises(svc):
    with pytest.raises(UnknownModelError):
        svc.score(PROFILE, model="mars")


def test_global_model_is_off_without_its_artifacts(svc, tmp_path):
    for name in ["model_a_africa.joblib", "metrics.json"]:
        shutil.copy(svc.artifact_dir / name, tmp_path / name)
    s = GreenLendService(tmp_path)
    assert "global" not in s.health()["model_versions"] and s.economies_list() == []
    with pytest.raises(UnknownModelError):
        s.score(GLOBAL_PROFILE, model="global")


def test_global_model_is_off_with_old_metrics_without_bars(svc, tmp_path):
    for name in ["model_a_africa.joblib", "metrics.json", "model_a_global.joblib"]:
        shutil.copy(svc.artifact_dir / name, tmp_path / name)
    m = json.loads((svc.artifact_dir / "metrics_global.json").read_text())
    m.pop("bankable_bar_by_economy")
    (tmp_path / "metrics_global.json").write_text(json.dumps(m))
    assert "global" not in GreenLendService(tmp_path).models


# --- model="global" (Step 13 item 5) ---------------------------------------------

GLOBAL_PROFILE = {"economy": "KEN", "location_type": "Rural", "phone": "Yes", "education": "Secondary",
                  "work": "In workforce", "income": "Q2", "age": 34}


def test_global_score_shape_and_bar(svc):
    r = svc.score(GLOBAL_PROFILE, model="global")
    assert set(r) == SCORE_KEYS
    assert r["model"] == "global" and r["data_source"] == "worldbank_findex_2025_microdata"
    assert r["bankable_bar"] == round(svc.bankable_bar_by_economy["KEN"], 4)
    assert r["segment"] == ("underserved_likely" if r["inclusion_score"] >= r["bankable_bar"] else "low")


def test_global_explain_shape(svc):
    r = svc.explain({**GLOBAL_PROFILE, "gender": "Female"}, model="global")  # gender stripped
    assert set(r) == EXPLAIN_KEYS
    for x in r["positives"] + r["negatives"]:
        assert set(x) == REASON_KEYS and x["feature"] in schemas.GLOBAL_FEATURES and x["feature"] != "economy"
    json.dumps(r)


def test_global_bar_is_per_economy(svc):
    tza = svc.score({**GLOBAL_PROFILE, "economy": "TZA"}, model="global")["bankable_bar"]
    ken = svc.score(GLOBAL_PROFILE, model="global")["bankable_bar"]
    assert tza != ken


@pytest.mark.parametrize("bad", [{"economy": "XXX"}, {"economy": None}, {"phone": "Maybe"},
                                 {"age": 14}, {"age": 30.5}, {"age": True}])
def test_global_invalid_profile_raises(svc, bad):
    with pytest.raises(InvalidProfileError):
        svc.score({**GLOBAL_PROFILE, **bad}, model="global")


def test_africa_profile_with_global_model_raises(svc):
    with pytest.raises(InvalidProfileError):
        svc.score(PROFILE, model="global")


def test_economies_list(svc):
    rows = svc.economies_list()
    assert all(r["data_source"] == "worldbank_findex_2025_microdata" for r in rows)
    assert len(rows) == 140 and rows == sorted(rows, key=lambda r: r["name"])
    assert all(0 < r["bankable_bar"] < 1 for r in rows)


def test_results_are_copies(svc):
    svc.presets()[0]["profile"]["country"] = "Mars"
    assert svc.presets()[0]["profile"]["country"] == "Kenya"


# --- numpy / JSON safety ------------------------------------------------------

def test_profile_from_a_dataframe_row_is_accepted(svc):
    df = pd.DataFrame([PROFILE])
    row = {col: df[col].iloc[0] for col in df.columns}  # column-wise access gives np.int64
    assert isinstance(row["age_of_respondent"], np.integer)
    assert svc.score(row) == svc.score(PROFILE)
    np_row = {**PROFILE, "age_of_respondent": np.float64(34.0), "country": np.str_("Kenya")}
    assert svc.score(np_row) == svc.score(PROFILE)


@pytest.mark.parametrize("bad", [np.nan, float("inf"), None, True, np.bool_(True)])
def test_bad_numbers_are_rejected(svc, bad):
    with pytest.raises(InvalidProfileError):
        svc.score({**PROFILE, "household_size": bad})


def test_every_output_is_strict_json(svc):
    for out in [svc.score(PROFILE), svc.explain(PROFILE), svc.cohorts(), svc.presets(), svc.health()]:
        json.dumps(out, allow_nan=False)  # raises on numpy types or NaN


# --- cohort file contract -------------------------------------------------------

def _cohort_df(**override):
    p = dict(PROFILE)
    row = {"cohort_id": "KE-Urban-Yes-Self_employed", "country": "Kenya", "location_type": "Urban",
           "cellphone_access": "Yes", "job_type": "Self employed", "n_unbanked": 140,
           "share_look_bankable": 0.21, "avg_score": 0.55, "suggested_product": "Micro-loan (via mobile money)",
           "representative_profile": json.dumps(p), "data_source": "zindi_financial_inclusion_africa"}
    row.update(override)
    return pd.DataFrame([row])


def test_cohort_file_is_loaded_as_plain_python(tmp_path):
    path = tmp_path / "priority_cohorts.parquet"
    _cohort_df().to_parquet(path, index=False)
    rows = load_cohorts(path)
    assert type(rows[0]["n_unbanked"]) is int and type(rows[0]["share_look_bankable"]) is float
    assert rows[0]["representative_profile"] == PROFILE
    json.dumps(rows, allow_nan=False)


@pytest.mark.parametrize("override", [
    {"share_look_bankable": 38.0},   # percentage instead of share
    {"avg_score": 55.0},
    {"share_look_bankable": np.nan},
    {"n_unbanked": 12},              # should have been suppressed
])
def test_cohort_file_with_wrong_scale_or_size_fails_at_startup(tmp_path, override):
    path = tmp_path / "priority_cohorts.parquet"
    _cohort_df(**override).to_parquet(path, index=False)
    with pytest.raises(ArtifactError):
        load_cohorts(path)


def test_cohort_file_missing_column_fails(tmp_path):
    path = tmp_path / "priority_cohorts.parquet"
    _cohort_df().drop(columns="share_look_bankable").to_parquet(path, index=False)
    with pytest.raises(ArtifactError):
        load_cohorts(path)


# --- artifact hash covers every artifact ---------------------------------------

def test_artifact_hash_changes_when_metrics_or_cohorts_change(svc, tmp_path):
    for name in ["model_a_africa.joblib", "metrics.json"]:
        shutil.copy(svc.artifact_dir / name, tmp_path / name)
    h0 = GreenLendService(tmp_path).health()["artifact_hash"]

    m = json.loads((tmp_path / "metrics.json").read_text())
    m["bankable_bar"] = m["bankable_bar"] - 0.01           # same model, new bar
    (tmp_path / "metrics.json").write_text(json.dumps(m))
    h1 = GreenLendService(tmp_path).health()["artifact_hash"]

    _cohort_df().to_parquet(tmp_path / "priority_cohorts.parquet", index=False)
    s2 = GreenLendService(tmp_path)
    h2 = s2.health()["artifact_hash"]
    assert len({h0, h1, h2}) == 3
    assert "cohorts" not in s2.health()["stubs"]


# --- bankable_bar is on the deployed model's scale ------------------------------

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed" / "zindi_clean.parquet"


def test_deployed_model_flags_about_x_pct_of_the_unbanked(svc):
    """Score all of Train with the DEPLOYED model: the share of the unbanked marked
    underserved_likely must be close to the reference X% (hold-out). If not, the bar
    and the model come from different runs or scales."""
    if not PROCESSED.exists():
        pytest.skip("run `make etl` first")
    df = pd.read_parquet(PROCESSED)
    unbanked = df[df[schemas.TARGET] == 0]
    scores = svc.models["africa"].predict_proba(unbanked[schemas.MODEL_FEATURES])[:, 1]
    bars = [svc.bar_for(c) for c in unbanked["country"].astype(str)]
    x_deployed = float((scores >= bars).mean())
    x_ref = svc.metrics["holdout"]["at_bankable_bar"]["x_pct_unbanked_look_bankable"]
    assert abs(x_deployed - x_ref) <= 0.03, (x_deployed, x_ref)
    check = svc.metrics.get("bankable_bar_check")
    if check is not None:  # written by train_a.py since the bar-check change
        assert check["ok"]
        assert check["x_pct_deployed_model"] == pytest.approx(x_deployed, abs=1e-9)


def test_bar_follows_the_country(svc):
    for country in schemas.COUNTRIES:
        r = svc.score({**PROFILE, "country": country})
        assert r["bankable_bar"] == round(svc.bar_for(country), 4)
        assert r["bar_policy"] == svc.bar_policy
    if svc.bar_policy == "per_country":
        assert set(svc.bankable_bar_by_country) == set(schemas.COUNTRIES)
        assert len({svc.bar_for(c) for c in schemas.COUNTRIES}) > 1


def test_explain_is_real_after_step7(svc):
    assert svc.health()["stubs"] == []
    r = svc.explain(PROFILE)
    assert r["source"] == "template"
    assert r["positives"] and "placeholder" not in r["text"].lower()
