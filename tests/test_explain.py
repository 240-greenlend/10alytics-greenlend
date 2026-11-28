"""Persona tests for the product rule (explain.suggest_product).

Job is checked before phone: a salaried nurse with a phone should get a salary
account, not a mobile wallet.
"""

import pytest

from greenlend import explain
from greenlend.presets import PRESETS
from greenlend.service import validate_profile

BASE = {
    "country": "Kenya", "location_type": "Rural", "household_size": 4, "age_of_respondent": 35,
    "relationship_with_head": "Head of Household", "marital_status": "Married/Living together",
    "education_level": "Primary education",
}


def persona(job: str, phone: str) -> dict:
    return validate_profile({**BASE, "job_type": job, "cellphone_access": phone})


def esther() -> dict:
    return next(p["profile"] for p in PRESETS if p["id"] == "preset-esther")


def test_esther_salaried_nurse_with_phone_gets_salary_account():
    p = esther()
    assert p["cellphone_access"] == "Yes"
    assert explain.suggest_product(p) == explain.SALARY_ACCOUNT


def test_farmer_with_phone_gets_agri_input_loan_via_mobile_money():
    assert explain.suggest_product(persona("Farming and Fishing", "Yes")) == "Agri input loan (via mobile money)"


def test_remittance_dependent_with_phone_gets_mobile_wallet():
    assert explain.suggest_product(persona("Remittance Dependent", "Yes")) == explain.MOBILE_WALLET


def test_no_income_no_phone_gets_group_savings():
    assert explain.suggest_product(persona("No Income", "No")) == explain.GROUP_SAVINGS


@pytest.mark.parametrize("job", ["Formally employed Government", "Formally employed Private"])
@pytest.mark.parametrize("phone", ["Yes", "No"])
def test_formal_job_beats_phone(job, phone):
    assert explain.suggest_product(persona(job, phone)) == explain.SALARY_ACCOUNT


def test_every_suggestion_is_a_listed_product():
    from greenlend import schemas
    for job in schemas.JOB:
        for phone in schemas.YES_NO:
            assert explain.suggest_product(persona(job, phone)) in explain.PRODUCTS
