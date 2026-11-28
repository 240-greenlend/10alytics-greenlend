"""Step 6: OOF scores, X%, priority list (local) and priority cohorts (committed)."""

import json
from pathlib import Path

import pandas as pd
import pytest

from greenlend import priority, schemas, train_a
from greenlend.data_policy import MIN_COHORT_SIZE, PERSON_LEVEL_COLUMNS, check_table
from greenlend.service import GreenLendService, validate_profile

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed" / "zindi_clean.parquet"


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if not PROCESSED.exists():
        pytest.skip("run `make etl` first")
    tmp = tmp_path_factory.mktemp("priority")
    df = pd.read_parquet(PROCESSED)
    sample = df.sample(frac=1, random_state=0).groupby(["country", schemas.TARGET]).head(400)
    data = tmp / "sample.parquet"
    sample.to_parquet(data, index=False)
    out = tmp / "out"
    train_a.train(data, out, train_a.Config.quick(), manifest_path=tmp / "manifest.json", verbose=False)
    before = json.loads((out / "metrics.json").read_text())
    bar_before = {"global": before["bankable_bar"], "by_country": before["bankable_bar_by_country"]}
    result = priority.run(data, out, verbose=False)
    return out, result, sample, bar_before


def test_bar_is_reused_not_recomputed(run):
    out, result, _, bar_before = run
    m = json.loads((out / "metrics.json").read_text())
    assert {"global": m["bankable_bar"], "by_country": m["bankable_bar_by_country"]} == bar_before == result["bars"]
    assert result["bar_policy"] == m["bar_policy"] == "per_country"
    assert m["priority"]["model_version"] == m["model_version"]


def test_x_pct_matches_the_list(run):
    out, result, sample, _ = run
    plist = pd.read_parquet(out / "priority_list.parquet")
    assert len(plist) == len(sample)
    unbanked = plist[plist["bank_account"] == 0]
    x = (unbanked["segment"] == "underserved_likely").mean()
    assert result["x_pct_unbanked_look_bankable"] == pytest.approx(x)
    assert 0 < x < 1
    assert set(result["by_country"]) == set(schemas.COUNTRIES)


def test_priority_list_has_no_raw_features(run):
    out, _, _, _ = run
    plist = pd.read_parquet(out / "priority_list.parquet")
    assert list(plist.columns) == priority.LIST_COLUMNS
    raw = set(schemas.MODEL_FEATURES) - {"country", "location_type"}
    assert not raw & set(plist.columns)
    assert set(plist["segment"]) <= {"banked_like", "underserved_likely", "low"}
    assert (plist.loc[plist["bank_account"] == 1, "segment"] == "banked_like").all()


def test_cohorts_pass_data_policy(run):
    out, _, _, _ = run
    cohorts = pd.read_parquet(out / "priority_cohorts.parquet")
    assert check_table(cohorts, "priority_cohorts") == []
    assert not PERSON_LEVEL_COLUMNS & set(cohorts.columns)
    assert (cohorts["n_unbanked"] >= MIN_COHORT_SIZE).all()
    assert cohorts["share_look_bankable"].between(0, 1).all()
    assert cohorts["avg_score"].between(0, 1).all()
    assert cohorts["cohort_id"].is_unique
    assert (cohorts["data_source"] == "zindi_financial_inclusion_africa").all()


def test_cohorts_sorted_by_reach(run):
    out, _, _, _ = run
    c = pd.read_parquet(out / "priority_cohorts.parquet")
    reach = (c["share_look_bankable"] * c["n_unbanked"]).tolist()
    assert reach == sorted(reach, reverse=True)


def test_suppression_is_reported(run):
    out, result, sample, _ = run
    s = result["suppression"]
    n_unbanked = int((sample[schemas.TARGET] == 0).sum())
    assert s["n_cohorts_kept"] + s["n_cohorts_suppressed"] == s["n_cohorts_total"]
    assert result["people_in_cohorts"] + s["n_people_suppressed"] == n_unbanked


def test_service_serves_real_cohorts(run):
    out, _, _, _ = run
    svc = GreenLendService(out)
    assert "cohorts" not in svc.health()["stubs"]
    rows = svc.cohorts()
    assert rows
    for r in rows:
        validate_profile(r["representative_profile"])
        svc.explain(r["representative_profile"])


def test_representative_profile_is_mode_and_median():
    g = pd.DataFrame({
        "country": ["Kenya"] * 3, "location_type": ["Urban"] * 3, "cellphone_access": ["Yes"] * 3,
        "relationship_with_head": ["Spouse", "Head of Household", "Spouse"],
        "marital_status": ["Widowed", "Widowed", "Dont know"],
        "education_level": ["Primary education", "Secondary education", "Tertiary education"],  # tie
        "job_type": ["Self employed"] * 3,
        "household_size": [2, 3, 10], "age_of_respondent": [30, 41, 50],
    })
    p = priority.representative_profile(g)
    assert p["relationship_with_head"] == "Spouse"
    assert p["education_level"] == "Primary education"  # ties broken alphabetically
    assert p["household_size"] == 3 and p["age_of_respondent"] == 41
    assert list(p) == schemas.MODEL_FEATURES


def test_cohort_id_is_safe():
    keys = {"country": "Uganda", "location_type": "Rural", "cellphone_access": "No",
            "job_type": "Dont Know/Refuse to answer"}
    assert priority.cohort_id(keys) == "UG-Rural-No-Dont_Know_Refuse_to_answer"


def test_sensitivity_x_pct_falls_as_the_bar_gets_stricter(run):
    _, result, _, _ = run
    sens = result["x_pct_sensitivity"]
    assert list(sens) == ["p25", "p50", "p75"]
    assert sens["p25"]["x_pct"] >= sens["p50"]["x_pct"] >= sens["p75"]["x_pct"]
    assert sens["p50"]["x_pct"] == pytest.approx(result["x_pct_unbanked_look_bankable"])
