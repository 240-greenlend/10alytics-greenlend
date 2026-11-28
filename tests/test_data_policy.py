"""Enforce the data policy on everything git tracks.

- No tracked file under dataset/ or data/processed/.
- Every tracked .parquet: no person-level columns, has `data_source`,
  and no cohort with fewer than 20 people.
"""

import subprocess
from pathlib import Path

import pandas as pd
import pytest

from greenlend.data_policy import MIN_COHORT_SIZE, check_path, check_table

ROOT = Path(__file__).resolve().parents[1]


def tracked_files() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return out.stdout.splitlines()


def test_no_tracked_files_in_forbidden_folders():
    problems = [p for f in tracked_files() for p in check_path(f)]
    assert not problems, "\n".join(problems)


def test_tracked_parquet_files_follow_policy():
    problems = []
    for f in tracked_files():
        if f.endswith(".parquet"):
            problems += check_table(pd.read_parquet(ROOT / f), name=f)
    assert not problems, "\n".join(problems)


# --- The checker itself must catch violations --------------------------------

def _ok_cohorts(**overrides) -> pd.DataFrame:
    df = pd.DataFrame({
        "country": ["Kenya", "Uganda"],
        "location_type": ["Rural", "Urban"],
        "n_unbanked": [MIN_COHORT_SIZE, 150],
        "share_look_bankable": [0.2, 0.4],
        "data_source": ["zindi_financial_inclusion_africa"] * 2,
    })
    return df.assign(**overrides)


def test_checker_accepts_valid_cohort_table():
    assert check_table(_ok_cohorts()) == []


@pytest.mark.parametrize("col", ["profile_id", "uniqueid", "age_of_respondent", "household_size",
                                 "relationship_with_head", "wpid_random", "idstd"])
def test_checker_rejects_person_level_columns(col):
    assert any("person-level" in p for p in check_table(_ok_cohorts(**{col: ["a", "b"]})))


def test_checker_rejects_small_cohorts():
    df = _ok_cohorts(n_unbanked=[MIN_COHORT_SIZE - 1, 150])
    assert any("< 20" in p for p in check_table(df))


def test_checker_requires_data_source():
    df = _ok_cohorts().drop(columns="data_source")
    assert any("data_source" in p for p in check_table(df))


def test_checker_rejects_forbidden_paths():
    assert check_path("dataset/Train.csv")
    assert check_path("data/processed/zindi_clean.parquet")
    assert not check_path("artifacts/priority_cohorts.parquet")
