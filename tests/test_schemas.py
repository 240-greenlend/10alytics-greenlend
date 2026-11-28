"""Check that schemas.py matches the real Zindi data (Step 2)."""

from pathlib import Path

import pandas as pd
import pytest

from greenlend import schemas

DATA = Path(__file__).resolve().parents[1] / "dataset"
FILES = ["Financial_Inclusion_in_Africa_Train.csv", "Financial_Inclusion_in_Africa_Test.csv"]


@pytest.fixture(scope="module", params=FILES)
def df(request):
    path = DATA / request.param
    if not path.exists():
        pytest.skip(f"{path.name} not downloaded")
    return pd.read_csv(path)


@pytest.mark.parametrize("col", list(schemas.CATEGORIES) + list(schemas.AUDIT_ONLY))
def test_every_value_is_in_the_lists(df, col):
    allowed = {**schemas.CATEGORIES, **schemas.AUDIT_ONLY}[col]
    unknown = set(df[col].unique()) - set(allowed)
    assert not unknown, f"{col}: values missing from schemas.py: {unknown}"


@pytest.mark.parametrize("col", list(schemas.CATEGORIES))
def test_no_unused_categories(col):
    # Every listed value must occur in Train; otherwise the model never saw it.
    path = DATA / FILES[0]
    if not path.exists():
        pytest.skip("Train not downloaded")
    seen = set(pd.read_csv(path, usecols=[col])[col].unique())
    unused = set(schemas.CATEGORIES[col]) - seen
    assert not unused, f"{col}: listed but never seen in Train: {unused}"


def test_numeric_ranges(df):
    lo, hi = schemas.AGE_RANGE
    assert df["age_of_respondent"].between(lo, hi).all()
    lo, hi = schemas.HOUSEHOLD_RANGE
    assert df["household_size"].between(lo, hi).all()


def test_no_missing_values(df):
    assert not df[schemas.MODEL_FEATURES].isna().any().any()


def test_profile_id_is_unique(df):
    ids = [schemas.make_profile_id(c, u) for c, u in zip(df["country"], df["uniqueid"])]
    assert len(set(ids)) == len(ids)


def test_gender_is_not_a_model_feature():
    assert "gender_of_respondent" not in schemas.MODEL_FEATURES


def test_target_values():
    path = DATA / FILES[0]
    if not path.exists():
        pytest.skip("Train not downloaded")
    y = pd.read_csv(path, usecols=[schemas.TARGET])[schemas.TARGET]
    assert set(y.unique()) == set(schemas.TARGET_MAP)
