"""Explanations (Step 7): product rule now; SHAP reasons + template text in Step 7.

The product rule is shared by the service (live /explain) and the cohort
builder (Step 6), so every surface suggests the same product.
"""

from __future__ import annotations

from typing import Any

SALARY_ACCOUNT = "Basic bank account + salary account"
AGRI_LOAN = "Agri input loan"
MICRO_LOAN = "Micro-loan"
MOBILE_WALLET = "Mobile-money wallet / savings"
GROUP_SAVINGS = "Group savings (chama) onboarding"
VIA_MOBILE = " (via mobile money)"

FORMAL_JOBS = {"Formally employed Government", "Formally employed Private"}

# Every value suggest_product() can return (the API contract lists these).
PRODUCTS: list[str] = [
    SALARY_ACCOUNT,
    AGRI_LOAN + VIA_MOBILE, AGRI_LOAN,
    MICRO_LOAN + VIA_MOBILE, MICRO_LOAN,
    MOBILE_WALLET,
    GROUP_SAVINGS,
]


def suggest_product(profile: dict[str, Any]) -> str:
    """Ordered rule, first match wins. Job comes before phone.

    1. formal job                → salary account (income is regular and documented)
    2. farming / self-employed   → agri input loan / micro-loan,
                                   "(via mobile money)" when the person has a phone
    3. phone                     → mobile-money wallet / savings
    4. otherwise                 → group savings (chama) onboarding
    """
    job, phone = profile["job_type"], profile["cellphone_access"] == "Yes"
    if job in FORMAL_JOBS:
        return SALARY_ACCOUNT
    if job in ("Farming and Fishing", "Self employed"):
        loan = AGRI_LOAN if job == "Farming and Fishing" else MICRO_LOAN
        return loan + (VIA_MOBILE if phone else "")
    if phone:
        return MOBILE_WALLET
    return GROUP_SAVINGS
