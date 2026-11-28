"""Step 5: smoke tests for train_a (fast: sample + --quick config)."""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from greenlend import schemas, train_a

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed" / "zindi_clean.parquet"


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if not PROCESSED.exists():
        pytest.skip("run `make etl` first")
    tmp = tmp_path_factory.mktemp("train")
    df = pd.read_parquet(PROCESSED)
    # up to 400 rows per country x target (shuffle, then take the first rows of each group)
    sample = df.sample(frac=1, random_state=0).groupby(["country", schemas.TARGET]).head(400)
    data = tmp / "sample.parquet"
    sample.to_parquet(data, index=False)
    manifest = tmp / "manifest.json"
    manifest.write_text(json.dumps({"data": {"x": {"sha256": "keep-me"}}, "models": {}}))
    metrics = train_a.train(data, tmp / "out", train_a.Config.quick(), manifest_path=manifest, verbose=False)
    return tmp, metrics, manifest, sample


def test_metrics_have_required_keys(run):
    _, m, _, _ = run
    for key in ["cv", "holdout", "bankable_bar", "reference_only", "fairness_at_bankable_bar",
                "calibration_bins", "score_type", "model_version"]:
        assert key in m
    assert set(m["cv"]) == {"logreg", "lgbm"}
    assert m["score_type"] == "inclusion_score_uncalibrated"


def test_bankable_bar_is_a_valid_score(run):
    _, m, _, _ = run
    assert 0 < m["bankable_bar"] < 1


def test_fairness_covers_all_groups(run):
    _, m, _, _ = run
    f = m["fairness_at_bankable_bar"]
    assert set(f) == {"gender", "location", "country", "gender_x_location"}
    assert set(f["gender"]["groups"]) == {"Female", "Male"}


def test_model_file_predicts_and_ignores_gender(run):
    tmp, _, _, sample = run
    model = joblib.load(tmp / "out" / "model_a_africa.joblib")
    scores = model.predict_proba(sample[schemas.MODEL_FEATURES].head(50))[:, 1]
    assert np.all((scores >= 0) & (scores <= 1))
    assert "gender_of_respondent" not in schemas.MODEL_FEATURES


def test_manifest_is_merged_not_overwritten(run):
    _, m, manifest, _ = run
    data = json.loads(manifest.read_text())
    assert data["data"]["x"]["sha256"] == "keep-me"
    assert data["models"]["africa"]["model_version"] == m["model_version"]
    assert data["models"]["africa"]["bankable_bar"] == m["bankable_bar"]


def test_recall_at_k():
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 1])
    s = np.array([.9, .8, .7, .1, .1, .1, .1, .1, .1, .05])
    assert train_a.recall_at_k(y, s, k=0.1) == pytest.approx(1 / 3)
    assert train_a.recall_at_k(y, s, k=0.3) == pytest.approx(2 / 3)
