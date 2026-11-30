"""API tests (Step 9). Run against the real service; values that are stubs today
(explain text, cohort rows) are only checked for shape, so these keep passing
when Steps 6-7 replace the function bodies."""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from greenlend.api import app
from greenlend.service import get_service

PROFILE = {
    "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
    "household_size": 4, "age_of_respondent": 34,
    "relationship_with_head": "Head of Household", "marital_status": "Married/Living together",
    "education_level": "Secondary education", "job_type": "Self employed",
}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db = tmp_path_factory.mktemp("decisions") / "decisions.sqlite"
    mp = pytest.MonkeyPatch()
    mp.setenv("DECISIONS_DB", str(db))
    with TestClient(app) as c:
        c.db_path = db
        yield c
    mp.undo()


def test_health_200(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert {"model_versions", "artifact_hash", "artifacts", "bankable_bar", "stubs"} <= body.keys()


def test_score_valid_profile(client):
    r = client.post("/score", json=PROFILE)
    assert r.status_code == 200
    body = r.json()
    assert 0 <= body["inclusion_score"] <= 1
    assert body["score_type"] == "ranking_score"
    assert body["segment"] in {"underserved_likely", "low"}
    assert body["model_version"] != "stub"


def test_score_matches_service(client):
    """API and local fallback must agree."""
    assert client.post("/score", json=PROFILE).json() == get_service().score(PROFILE)


@pytest.mark.parametrize("change", [
    {"job_type": "Astronaut"},
    {"age_of_respondent": 15},
    {"age_of_respondent": "34"},
    {"age_of_respondent": 34.5},
    {"household_size": 0},
    {"model": "nope"},
])
def test_invalid_input_is_422(client, change):
    assert client.post("/score", json={**PROFILE, **change}).status_code == 422


def test_missing_field_is_422(client):
    body = {k: v for k, v in PROFILE.items() if k != "country"}
    assert client.post("/score", json=body).status_code == 422


@pytest.mark.parametrize("key", ["gender_of_respondent", "gender"])
def test_gender_is_blocked_with_422(client, key):
    assert client.post("/score", json={**PROFILE, key: "Female"}).status_code == 422
    assert client.post("/explain", json={**PROFILE, key: "Female"}).status_code == 422


# --- model="global" (Step 13 item 5) ---------------------------------------------

GLOBAL_PROFILE = {"model": "global", "economy": "KEN", "location_type": "Rural", "phone": "Yes",
                  "education": "Secondary", "work": "In workforce", "income": "Q2", "age": 34}


def test_global_model_scores_findex_fields(client):
    r = client.post("/score", json=GLOBAL_PROFILE)
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "global" and body["model_version"].startswith("global-")
    assert body["data_source"] == "worldbank_findex_2025_microdata"
    assert 0 <= body["inclusion_score"] <= 1 and 0 < body["bankable_bar"] < 1


def test_global_explain_names_the_economy(client):
    r = client.post("/explain", json=GLOBAL_PROFILE)
    assert r.status_code == 200
    assert "bankable bar for Kenya" in r.json()["text"]
    assert all(x["feature"] != "economy" for x in r.json()["positives"] + r.json()["negatives"])


def test_zindi_fields_with_global_model_are_422(client):
    r = client.post("/score", json={**PROFILE, "model": "global"})
    assert r.status_code == 422


@pytest.mark.parametrize("change", [{"economy": "XXX"}, {"economy": "ken"}, {"income": "rich"},
                                    {"age": 14}, {"age": "34"}, {"gender": "Female"}, {"female": 1}])
def test_global_bad_input_is_422(client, change):
    assert client.post("/score", json={**GLOBAL_PROFILE, **change}).status_code == 422


def test_findex_fields_without_model_global_are_422(client):
    body = {k: v for k, v in GLOBAL_PROFILE.items() if k != "model"}
    assert client.post("/score", json=body).status_code == 422


def test_africa_422_loc_has_no_union_tag(client):
    detail = client.post("/score", json={**PROFILE, "country": "Mars"}).json()["detail"]
    assert detail[0]["loc"] == ["body", "country"]


def test_economies_lists_the_trained_economies(client):
    rows = client.get("/economies").json()
    assert len(rows) == 140
    assert {"economy": "KEN", "name": "Kenya"}.items() <= next(r for r in rows if r["economy"] == "KEN").items()
    assert client.get("/health").json()["model_versions"]["global"].startswith("global-")


def test_explain_shape(client):
    r = client.post("/explain", json=PROFILE)
    assert r.status_code == 200
    body = r.json()
    assert {"inclusion_score", "positives", "negatives", "text", "suggested_product", "source"} <= body.keys()


def test_cohorts_country_filter(client):
    r = client.get("/cohorts", params={"country": "Kenya"})
    assert r.status_code == 200
    rows = r.json()
    assert all(row["country"] == "Kenya" for row in rows)
    assert all(row["n_unbanked"] >= 20 for row in rows)
    assert all(0 <= row["share_look_bankable"] <= 1 and 0 <= row["avg_score"] <= 1 for row in rows)


def test_cohorts_bad_filter_and_limit(client):
    assert client.get("/cohorts", params={"country": "Atlantis"}).status_code == 422
    assert client.get("/cohorts", params={"limit": -1}).status_code == 422
    assert len(client.get("/cohorts", params={"limit": 1}).json()) <= 1


def test_every_cohort_profile_is_explainable(client):
    for row in client.get("/cohorts", params={"limit": 500}).json():
        assert client.post("/explain", json=row["representative_profile"]).status_code == 200


def test_presets(client):
    rows = client.get("/presets").json()
    assert len(rows) == 5
    for p in rows:
        assert client.post("/score", json=p["profile"]).status_code == 200


def test_decisions_saved_without_profile_data(client):
    r = client.post("/decisions", json={
        "subject_id": "preset-wanjiru", "decision": "edit", "edited_text": "Call her first.",
        "officer": "amina", "model_version": "africa-test"})
    assert r.status_code == 200
    out = r.json()
    assert isinstance(out["id"], int) and out["saved_at"].endswith("+00:00")
    with sqlite3.connect(client.db_path) as con:
        cols = [c[1] for c in con.execute("PRAGMA table_info(decisions)")]
        row = con.execute("SELECT subject_id, decision FROM decisions WHERE id=?", (out["id"],)).fetchone()
    assert row == ("preset-wanjiru", "edit")
    assert not set(cols) & set(PROFILE)  # no profile column exists


def test_decision_history_by_officer_newest_first(client):
    base = {"decision": "accept", "officer": "History Officer", "model_version": "v"}
    first = client.post("/decisions", json={**base, "subject_id": "custom-KE-0042"}).json()
    second = client.post("/decisions", json={**base, "subject_id": "preset-joseph",
                                              "decision": "reject"}).json()
    client.post("/decisions", json={**base, "subject_id": "x", "officer": "Someone Else"})
    r = client.get("/decisions", params={"officer": "History Officer"})
    assert r.status_code == 200
    rows = r.json()
    assert [row["id"] for row in rows] == [second["id"], first["id"]]
    assert rows[1]["subject_id"] == "custom-KE-0042"
    assert set(rows[0]) == {"id", "subject_id", "decision", "edited_text", "officer",
                            "model_version", "saved_at"}
    assert client.get("/decisions", params={"officer": "History Officer", "limit": 1}).json()[0]["id"] == second["id"]
    assert client.get("/decisions").status_code == 422  # officer is required


def test_decisions_reject_bad_input(client):
    base = {"subject_id": "x", "decision": "accept", "model_version": "v"}
    assert client.post("/decisions", json={**base, "decision": "maybe"}).status_code == 422
    assert client.post("/decisions", json={**base, "profile": PROFILE}).status_code == 422
    assert client.post("/decisions", json={"decision": "accept", "model_version": "v"}).status_code == 422


def test_responses_are_strict_json(client):
    for path in ("/health", "/presets", "/cohorts"):
        json.dumps(client.get(path).json(), allow_nan=False)


def test_cors_header(client):
    r = client.get("/health", headers={"Origin": "https://example.org"})
    assert r.headers["access-control-allow-origin"] == "*"
