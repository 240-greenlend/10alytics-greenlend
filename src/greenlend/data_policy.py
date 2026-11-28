"""Data policy: what may be committed to git.

Rules (see README "What is and isn't in git"):
- No raw or row-level (person- or firm-level) data in git.
- Every committed table has a `data_source` column.
- Cohort tables suppress any cohort with fewer than MIN_COHORT_SIZE people.

Training code calls `check_table()` before writing a committed artifact, and
tests/test_data_policy.py runs the same check on every git-tracked parquet.
"""

from __future__ import annotations

import pandas as pd

MIN_COHORT_SIZE = 20

# Columns that only exist in person- or firm-level data. A committed table that
# has any of them is leaking row-level data.
PERSON_LEVEL_COLUMNS: frozenset[str] = frozenset(
    {
        # Zindi
        "profile_id", "uniqueid", "age_of_respondent", "household_size",
        "relationship_with_head", "marital_status", "gender_of_respondent", "bank_account",
        # Findex microdata
        "wpid_random", "wgt", "age", "female", "account",
        # Enterprise Surveys microdata
        "idstd", "wstrict",
        # Model outputs per person
        "explanation_text",
    }
)

# Columns that hold the number of people in a cohort.
COHORT_SIZE_COLUMNS: tuple[str, ...] = ("n_unbanked", "n_people")

# Paths that must never be tracked at all.
FORBIDDEN_PATH_PREFIXES: tuple[str, ...] = ("dataset/", "data/processed/")


def check_table(df: pd.DataFrame, name: str = "table") -> list[str]:
    """Return a list of policy violations (empty list = OK)."""
    problems: list[str] = []

    leaked = sorted(PERSON_LEVEL_COLUMNS & set(df.columns))
    if leaked:
        problems.append(f"{name}: person-level columns {leaked}")

    if "data_source" not in df.columns:
        problems.append(f"{name}: missing 'data_source' column")
    elif df["data_source"].isna().any():
        problems.append(f"{name}: empty 'data_source' values")

    for col in COHORT_SIZE_COLUMNS:
        if col in df.columns:
            small = int((df[col] < MIN_COHORT_SIZE).sum())
            if small:
                problems.append(f"{name}: {small} cohort row(s) with {col} < {MIN_COHORT_SIZE}")

    return problems


def check_path(path: str) -> list[str]:
    """Violations based on the file path alone."""
    return [f"{path}: tracked under forbidden folder {p}" for p in FORBIDDEN_PATH_PREFIXES if path.startswith(p)]
