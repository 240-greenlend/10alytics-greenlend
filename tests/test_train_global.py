"""Step 13: A-Global training (quick run on a sample)."""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from greenlend import schemas, train_a, train_global
from greenlend.explain import Explainer

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed" / "findex_clean.parquet"


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if not PROCESSED.exists():
        pytest.skip("run `make etl-findex` first")
    tmp = tmp_path_factory.mktemp("global")
    df = pd.read_parquet(PROCESSED)
    keep = df["economy"].isin(["KEN", "TZA", "UGA", "GHA", "NGA", "IND", "BRA", "DEU"])
    sample = df[keep].sample(frac=1, random_state=0).groupby(["economy", "account"]).head(250)
    data = tmp / "sample.parquet"
    sample.to_parquet(data, index=False)
    out = tmp / "out"
    m = train_global.train(data, out, train_a.Config.quick(), manifest_path=tmp / "manifest.json",
                           verbose=False, chart_path=tmp / "chart.png")
    return tmp, out, m, sample


def test_metrics_shape(run):
    _, out, m, _ = run
    assert json.loads((out / "metrics_global.json").read_text())["model_version"] == m["model_version"]
    assert m["winner"] in {"logreg", "lgbm"} and m["weighted"] is True
    for key in ["pr_auc", "roc_auc", "base_rate"]:
        assert 0 <= m["holdout"][key] <= 1
    assert "KEN" in m["holdout_by_economy"]
    assert m["features"] == schemas.GLOBAL_FEATURES and "gender" not in m["features"]


def test_model_predicts(run):
    _, out, _, sample = run
    pipe = joblib.load(out / "model_a_global.joblib")
    s = pipe.predict_proba(sample[schemas.GLOBAL_FEATURES].head(20))[:, 1]
    assert np.all((s >= 0) & (s <= 1))


def test_kenya_comparison_and_chart(run):
    tmp, out, m, _ = run
    c = m["kenya_driver_comparison"]
    if c is None:
        pytest.skip("Model A Africa or zindi_clean.parquet missing")
    for side in ("zindi_kenya", "findex_kenya"):
        assert sum(c[side]["driver_share"].values()) == pytest.approx(1.0)
    assert "Mobile phone" in c["zindi_kenya"]["driver_share"] and "Mobile phone" in c["findex_kenya"]["driver_share"]
    assert (out / "chart.png").exists()   # experiments keep the chart next to their artifacts


def test_manifest_entry(run):
    tmp, _, m, _ = run
    man = json.loads((tmp / "manifest.json").read_text())
    assert man["models"]["global"]["model_version"] == m["model_version"]
    assert "model_a_global.joblib" in man["artifacts"]


def test_explainer_adds_up_for_the_global_model(run):
    _, out, _, sample = run
    pipe = joblib.load(out / "model_a_global.joblib")
    X = sample[schemas.GLOBAL_FEATURES].head(30)
    e = Explainer(pipe, schemas.GLOBAL_FEATURES)
    contrib = e.contributions(X)
    assert list(contrib.columns) == schemas.GLOBAL_FEATURES
    p = pipe.predict_proba(X)[:, 1]
    np.testing.assert_allclose(contrib.sum(axis=1) + e.base_value, np.log(p / (1 - p)), atol=1e-6)


def test_bars_per_economy(run):
    _, _, m, sample = run
    assert set(m["bankable_bar_by_economy"]) == set(sample["economy"]) == set(m["economies"])
    assert all(0 < v < 1 for v in m["bankable_bar_by_economy"].values())
    assert m["economies"]["KEN"] == "Kenya" and m["bar_policy"] == "per_country"


def test_weighted_quantile():
    v, w = np.array([1.0, 2.0, 3.0]), np.array([1.0, 1.0, 10.0])
    assert train_global.weighted_quantile(v, w, 0.5) == 3.0
    assert train_global.weighted_quantile(v, np.ones(3), 0.5) == 2.0


def test_weighted_recall_at_k():
    y = np.array([1, 0, 1, 0])
    s = np.array([0.9, 0.8, 0.7, 0.1])
    w = np.array([1.0, 1.0, 2.0, 1.0])
    assert train_global.weighted_recall_at_k(y, s, w, 0.2) == pytest.approx(1 / 3)
    assert train_global.weighted_recall_at_k(y, s, np.ones(4), 1.0) == pytest.approx(1.0)
