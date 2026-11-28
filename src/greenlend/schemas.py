"""Single source of truth for the Zindi "Financial Inclusion in Africa" categories.

Pandera (data validation, Step 3) and Pydantic (API input, Step 9) both build on
these lists, so the data, the model and the API always accept the same values.

Spellings are copied exactly from the dataset, including its typos
("Seperated", "Dont know"). Do not "fix" them: the API would then reject
values the model was trained on.
"""

from __future__ import annotations

# --- Categories (verified against Train and Test, 2026-11-28) ---------------

COUNTRIES: list[str] = ["Kenya", "Rwanda", "Tanzania", "Uganda"]

LOCATION: list[str] = ["Rural", "Urban"]

YES_NO: list[str] = ["Yes", "No"]

GENDER: list[str] = ["Female", "Male"]  # audit only, never a model input

# The variable definitions also list "Dont know", but it never occurs in Train
# or Test. It is left out so the API only accepts values the model has seen.
RELATIONSHIP: list[str] = [
    "Head of Household",
    "Spouse",
    "Child",
    "Parent",
    "Other relative",
    "Other non-relatives",
]

MARITAL: list[str] = [
    "Married/Living together",
    "Divorced/Seperated",
    "Widowed",
    "Single/Never Married",
    "Dont know",
]

# Ordered from least to most formal education; "Other/Dont know/RTA" last.
EDUCATION: list[str] = [
    "No formal education",
    "Primary education",
    "Secondary education",
    "Vocational/Specialised training",
    "Tertiary education",
    "Other/Dont know/RTA",
]

JOB: list[str] = [
    "Farming and Fishing",
    "Self employed",
    "Formally employed Government",
    "Formally employed Private",
    "Informally employed",
    "Remittance Dependent",
    "Government Dependent",
    "Other Income",
    "No Income",
    "Dont Know/Refuse to answer",
]

# --- Numeric ranges (observed: household 1–21, age 16–100) -------------------

AGE_RANGE: tuple[int, int] = (16, 100)
HOUSEHOLD_RANGE: tuple[int, int] = (1, 30)

# --- Feature groups -----------------------------------------------------------

CATEGORIES: dict[str, list[str]] = {
    "country": COUNTRIES,
    "location_type": LOCATION,
    "cellphone_access": YES_NO,
    "relationship_with_head": RELATIONSHIP,
    "marital_status": MARITAL,
    "education_level": EDUCATION,
    "job_type": JOB,
}

CAT_FEATURES: list[str] = list(CATEGORIES)
NUM_FEATURES: list[str] = ["household_size", "age_of_respondent"]
MODEL_FEATURES: list[str] = CAT_FEATURES + NUM_FEATURES

AUDIT_ONLY: dict[str, list[str]] = {"gender_of_respondent": GENDER}

ID_COLUMNS: list[str] = ["country", "uniqueid"]  # uniqueid repeats across countries
TARGET: str = "bank_account"
TARGET_MAP: dict[str, int] = {"Yes": 1, "No": 0}

# Not used as a feature: it is fully determined by country in this dataset.
DROPPED: list[str] = ["year", "uniqueid"]


def make_profile_id(country: str, uniqueid: str) -> str:
    """Build a globally unique id; Zindi's uniqueid is only unique per country."""
    return f"{country}_{uniqueid}"
