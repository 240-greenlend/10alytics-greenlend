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


# --- A-Global (Findex 2025) harmonised features, Step 13 -------------------------
# Codes in the Findex 2025 microdata (checked 2026-11-29 against the data; the file
# ships numeric codes only, so directions were confirmed from the distributions:
# urbanicity 1 is most common in Sub-Saharan Africa / South Asia, account rises with
# educ and inc_q, women have the lower account rate):
#   urbanicity 1 Rural · 2 Urban          con1 (has a mobile phone) 1 Yes · 2 No · 3 DK · 4 refused
#   educ 1 primary or less · 2 secondary · 3 tertiary
#   emp_in 1 in the workforce · 2 out of the workforce
#   inc_q 1 poorest … 5 richest            female 1 female · 2 male (audit only)
UNKNOWN = "Unknown"  # missing / don't know / refused, kept as its own level

GLOBAL_CATEGORIES: dict[str, list[str]] = {
    "location_type": ["Rural", "Urban", UNKNOWN],
    "phone": ["Yes", "No", UNKNOWN],
    "education": ["Primary or less", "Secondary", "Tertiary", UNKNOWN],
    "work": ["In workforce", "Out of workforce", UNKNOWN],
    # Categorical, not numeric: Lesotho has no income data at all, so a numeric
    # column would force dropping a whole economy.
    "income": ["Q1 (poorest)", "Q2", "Q3", "Q4", "Q5 (richest)", UNKNOWN],
}
# `economy` (ISO3 code, 140 economies) comes from the data, not from a fixed list.
GLOBAL_CAT_FEATURES: list[str] = ["economy", *GLOBAL_CATEGORIES]
GLOBAL_NUM_FEATURES: list[str] = ["age"]
GLOBAL_FEATURES: list[str] = GLOBAL_CAT_FEATURES + GLOBAL_NUM_FEATURES
GLOBAL_TARGET: str = "account"
GLOBAL_AGE_RANGE: tuple[int, int] = (15, 100)

# Zindi → harmonised levels (used for the Kenya driver comparison and LIMITS).
ZINDI_EDUCATION_TO_GLOBAL: dict[str, str] = {
    "No formal education": "Primary or less",
    "Primary education": "Primary or less",
    "Secondary education": "Secondary",
    "Vocational/Specialised training": "Secondary",
    "Tertiary education": "Tertiary",
    "Other/Dont know/RTA": UNKNOWN,
}
ZINDI_JOB_TO_GLOBAL: dict[str, str] = {
    "Farming and Fishing": "In workforce",
    "Self employed": "In workforce",
    "Formally employed Government": "In workforce",
    "Formally employed Private": "In workforce",
    "Informally employed": "In workforce",
    "Remittance Dependent": "Out of workforce",
    "Government Dependent": "Out of workforce",
    "No Income": "Out of workforce",
    "Other Income": UNKNOWN,  # can't tell from the label (27% of Uganda, EDA §3b)
    "Dont Know/Refuse to answer": UNKNOWN,
}

# Concepts shared by both models, for the Kenya driver comparison (feature → concept).
CONCEPTS_AFRICA: dict[str, str] = {
    "cellphone_access": "Mobile phone", "education_level": "Education", "job_type": "Work",
    "location_type": "Rural / urban", "age_of_respondent": "Age",
    "relationship_with_head": "Household role (Zindi only)",
    "marital_status": "Household role (Zindi only)", "household_size": "Household role (Zindi only)",
}
CONCEPTS_GLOBAL: dict[str, str] = {
    "phone": "Mobile phone", "education": "Education", "work": "Work",
    "location_type": "Rural / urban", "age": "Age", "income": "Income (Findex only)",
}
