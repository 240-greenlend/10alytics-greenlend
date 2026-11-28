"""Amina's customers: hand-made sample profiles for the Score a Profile page.

These are invented people, NOT rows copied from the dataset. Every value is
one the model was trained on (checked by tests/test_service.py).
"""

from __future__ import annotations

PRESETS: list[dict] = [
    {
        "id": "preset-wanjiru",
        "name": "Wanjiru, 34, Nairobi trader",
        "story": "Runs a market stall in Nairobi, sells by M-Pesa, has never opened a bank account.",
        "profile": {
            "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
            "household_size": 4, "age_of_respondent": 34,
            "relationship_with_head": "Head of Household",
            "marital_status": "Married/Living together",
            "education_level": "Secondary education", "job_type": "Self employed",
        },
    },
    {
        "id": "preset-joseph",
        "name": "Joseph, 52, rural farmer",
        "story": "Grows maize near Kisumu, no phone, saves cash at home between harvests.",
        "profile": {
            "country": "Kenya", "location_type": "Rural", "cellphone_access": "No",
            "household_size": 7, "age_of_respondent": 52,
            "relationship_with_head": "Head of Household",
            "marital_status": "Married/Living together",
            "education_level": "Primary education", "job_type": "Farming and Fishing",
        },
    },
    {
        "id": "preset-grace",
        "name": "Grace, 23, student with a phone",
        "story": "Final-year university student, lives with her parents, no income of her own yet.",
        "profile": {
            "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
            "household_size": 5, "age_of_respondent": 23,
            "relationship_with_head": "Child",
            "marital_status": "Single/Never Married",
            "education_level": "Tertiary education", "job_type": "No Income",
        },
    },
    {
        "id": "preset-daniel",
        "name": "Daniel, 41, informal worker",
        "story": "Does day labour on construction sites outside Kigali, paid in cash.",
        "profile": {
            "country": "Rwanda", "location_type": "Rural", "cellphone_access": "Yes",
            "household_size": 5, "age_of_respondent": 41,
            "relationship_with_head": "Head of Household",
            "marital_status": "Married/Living together",
            "education_level": "Primary education", "job_type": "Informally employed",
        },
    },
    {
        "id": "preset-esther",
        "name": "Esther, 29, salaried nurse",
        "story": "Nurse at a county hospital, salary paid monthly, wants to save for a house.",
        "profile": {
            "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
            "household_size": 2, "age_of_respondent": 29,
            "relationship_with_head": "Spouse",
            "marital_status": "Married/Living together",
            "education_level": "Vocational/Specialised training",
            "job_type": "Formally employed Government",
        },
    },
]
