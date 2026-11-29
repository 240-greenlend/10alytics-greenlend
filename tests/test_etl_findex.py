"""Step 13: Findex 2025 ETL (harmonised features, no account-derived columns)."""

from pathlib import Path

import pandas as pd
import pytest

from greenlend import etl_findex, schemas

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed" / "findex_clean.parquet"


def _raw(**over):
    row = {"economy": "Kenya", "economycode": "KEN", "regionwb": "Sub-Saharan Africa (excluding high income)",
           "wpid_random": 1, "wgt": 1.2, "female": 1, "age": 30, "educ": 2, "inc_q": 3, "emp_in": 1,
           "urbanicity": 2, "con1": 1, "account": 1}
    row.update(over)
    return pd.DataFrame([row])


def test_codes_are_mapped():
    df, _ = etl_findex.clean(_raw())
    r = df.iloc[0]
    assert (r.location_type, r.phone, r.education, r.work, r.income, r.gender) == \
        ("Urban", "Yes", "Secondary", "In workforce", "Q3", "Female")
    assert r.profile_id == "KEN_1" and r.economy == "KEN"


@pytest.mark.parametrize("col,code,feature", [
    ("con1", 3, "phone"), ("con1", 4, "phone"), ("educ", None, "education"),
    ("emp_in", None, "work"), ("urbanicity", None, "location_type"), ("inc_q", None, "income"),
])
def test_dont_know_refused_missing_become_unknown(col, code, feature):
    df, _ = etl_findex.clean(_raw(**{col: code}))
    assert df.iloc[0][feature] == schemas.UNKNOWN


def test_rows_without_age_are_dropped_and_counted():
    raw = pd.concat([_raw(), _raw(wpid_random=2, age=None)], ignore_index=True)
    df, report = etl_findex.clean(raw)
    assert len(df) == 1 and report["rows_dropped_missing_age_gender"] == 1


def test_no_account_derived_column_is_read():
    assert not any(c.startswith(etl_findex.LEAKY_PREFIXES) for c in etl_findex.RAW_COLUMNS if c != "account")
    assert list(etl_findex.OUTPUT_COLUMNS) == ["profile_id", "economy_name", "region", *schemas.GLOBAL_FEATURES,
                                               "gender", "wgt", schemas.GLOBAL_TARGET]


def test_processed_file():
    if not PROCESSED.exists():
        pytest.skip("run `make etl-findex` first")
    df = pd.read_parquet(PROCESSED)
    assert df["economy"].nunique() == 140
    assert "KEN" in set(df["economy"]) and "gender" not in schemas.GLOBAL_FEATURES
    for c, levels in schemas.GLOBAL_CATEGORIES.items():
        assert set(df[c]) <= set(levels), c
