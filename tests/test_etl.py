"""Step 3: tests for the Zindi ETL."""

from pathlib import Path

import pandas as pd
import pandera.errors
import pytest

from greenlend import etl_zindi, schemas

TRAIN = Path(__file__).resolve().parents[1] / "dataset" / "Financial_Inclusion_in_Africa_Train.csv"


@pytest.fixture(scope="module")
def raw_sample() -> pd.DataFrame:
    if not TRAIN.exists():
        pytest.skip("Train CSV not downloaded")
    raw = pd.read_csv(TRAIN)
    # 50 rows per country so the uniqueid-across-countries case is covered
    return raw.groupby("country", group_keys=False).head(50).reset_index(drop=True)


def test_clean_sample_passes_schema(raw_sample):
    out = etl_zindi.clean(raw_sample)
    assert len(out) == len(raw_sample)
    assert list(out.columns) == etl_zindi.OUTPUT_COLUMNS


def test_no_nulls_in_features(raw_sample):
    out = etl_zindi.clean(raw_sample)
    assert not out[schemas.MODEL_FEATURES].isna().any().any()


def test_target_is_binary(raw_sample):
    out = etl_zindi.clean(raw_sample)
    assert set(out[schemas.TARGET].unique()) <= {0, 1}


def test_profile_id_unique_even_when_uniqueid_repeats(raw_sample):
    out = etl_zindi.clean(raw_sample)
    assert out["uniqueid"].duplicated().any(), "sample should contain repeated uniqueids"
    assert out["profile_id"].is_unique


def test_whitespace_is_stripped(raw_sample):
    raw = raw_sample.copy()
    raw.loc[0, "job_type"] = "  " + raw.loc[0, "job_type"] + " "
    out = etl_zindi.clean(raw)
    assert out.loc[0, "job_type"] in schemas.JOB


def test_unknown_category_is_rejected(raw_sample):
    raw = raw_sample.copy()
    raw.loc[0, "job_type"] = "Astronaut"
    with pytest.raises(pandera.errors.SchemaErrors):
        etl_zindi.clean(raw)


def test_out_of_range_age_is_rejected(raw_sample):
    raw = raw_sample.copy()
    raw.loc[0, "age_of_respondent"] = 5
    with pytest.raises(pandera.errors.SchemaErrors):
        etl_zindi.clean(raw)


def test_unknown_target_value_is_rejected(raw_sample):
    raw = raw_sample.copy()
    raw.loc[0, schemas.TARGET] = "Maybe"
    with pytest.raises(ValueError):
        etl_zindi.clean(raw)


def test_run_writes_parquet(raw_sample, tmp_path):
    src = tmp_path / "train.csv"
    raw_sample.to_csv(src, index=False)
    dst = tmp_path / "out" / "zindi_clean.parquet"
    etl_zindi.run(src, dst)
    back = pd.read_parquet(dst)
    assert len(back) == len(raw_sample)
    etl_zindi.CLEAN_SCHEMA.validate(back)
