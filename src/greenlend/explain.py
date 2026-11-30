"""Step 7: SHAP reasons, template sentences and the product rule.

Used by:
- service.py       live /explain for one profile (Score a Profile, cohort click)
- priority.py      precomputed explanation_text for the local per-person list

How it works
1. `Explainer(pipe)` builds `shap.TreeExplainer(model)` from the saved pipeline at
   startup (tree_path_dependent, no background data), so no explainer file is
   committed. A LogisticRegression winner is explained with coef × value.
2. SHAP values of one-hot columns are summed back to the 9 original features.
   Units: log-odds (they add up to the model's raw score; see tests).
3. Top 3 positive and top 3 negative features → phrases → one paragraph.
4. Not listed as reasons: country / economy (market context; the bar is per country), and
   location_type for Tanzania (its urban/rural flag looks inverted, EDA §3b).
5. A-Global (Step 13) uses the same steps with the Findex features
   (GLOBAL_PHRASES, suggest_product_global, explain_rows_global).
6. Wording follows LIMITS.md B3: "signals that raise / lower the score", never
   "because of"; the score is a ranking, never a probability.
"""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

from greenlend import schemas

# --- Product rule (ordered, first match wins; job before phone) ---------------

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


def suggest_product_global(profile: dict[str, Any]) -> str:
    """Product rule for A-Global (Findex has no job type, only in / out of the workforce).

    Same products and order of reasoning as suggest_product(), on the fields Findex has:
    1. in the workforce → micro-loan, "(via mobile money)" when the person has a phone
       (Findex can't tell a formal job or farming apart, so no salary account / agri loan)
    2. phone            → mobile-money wallet / savings
    3. otherwise        → group savings (chama) onboarding
    """
    phone = profile["phone"] == "Yes"
    if profile["work"] == "In workforce":
        return MICRO_LOAN + (VIA_MOBILE if phone else "")
    if phone:
        return MOBILE_WALLET
    return GROUP_SAVINGS


# --- Phrases: (feature, value) → words. One per value of every category. ------

PHRASES: dict[tuple[str, str], str] = {
    ("country", "Kenya"): "lives in Kenya",
    ("country", "Rwanda"): "lives in Rwanda",
    ("country", "Tanzania"): "lives in Tanzania",
    ("country", "Uganda"): "lives in Uganda",
    ("location_type", "Rural"): "lives in a rural area",
    ("location_type", "Urban"): "lives in an urban area",
    ("cellphone_access", "Yes"): "has access to a mobile phone",
    ("cellphone_access", "No"): "has no access to a mobile phone",
    ("relationship_with_head", "Head of Household"): "is the head of the household",
    ("relationship_with_head", "Spouse"): "is the spouse of the household head",
    ("relationship_with_head", "Child"): "is a child of the household head",
    ("relationship_with_head", "Parent"): "is a parent of the household head",
    ("relationship_with_head", "Other relative"): "is another relative of the household head",
    ("relationship_with_head", "Other non-relatives"): "is not related to the household head",
    ("marital_status", "Married/Living together"): "is married or living with a partner",
    ("marital_status", "Divorced/Seperated"): "is divorced or separated",
    ("marital_status", "Widowed"): "is widowed",
    ("marital_status", "Single/Never Married"): "has never married",
    ("marital_status", "Dont know"): "did not state a marital status",
    ("education_level", "No formal education"): "has no formal education",
    ("education_level", "Primary education"): "has primary education",
    ("education_level", "Secondary education"): "has secondary education",
    ("education_level", "Vocational/Specialised training"): "has vocational or specialised training",
    ("education_level", "Tertiary education"): "has tertiary education",
    ("education_level", "Other/Dont know/RTA"): "did not state an education level",
    ("job_type", "Farming and Fishing"): "works in farming or fishing",
    ("job_type", "Self employed"): "is self-employed",
    ("job_type", "Formally employed Government"): "is formally employed by the government",
    ("job_type", "Formally employed Private"): "is formally employed in the private sector",
    ("job_type", "Informally employed"): "is informally employed",
    ("job_type", "Remittance Dependent"): "depends on remittances",
    ("job_type", "Government Dependent"): "depends on government support",
    ("job_type", "Other Income"): "has another source of income",
    ("job_type", "No Income"): "has no income",
    ("job_type", "Dont Know/Refuse to answer"): "did not state an income source",
}
NUMERIC_PHRASES: dict[str, str] = {
    "age_of_respondent": "is {value} years old",
    "household_size": "lives in a household of {value}",
}

# A-Global (Findex 2025). "Unknown" = missing, don't know or refused in the survey.
GLOBAL_PHRASES: dict[tuple[str, str], str] = {
    ("location_type", "Rural"): "lives in a rural area",
    ("location_type", "Urban"): "lives in an urban area",
    ("location_type", "Unknown"): "did not state a rural or urban area",
    ("phone", "Yes"): "has a mobile phone",
    ("phone", "No"): "has no mobile phone",
    ("phone", "Unknown"): "did not say whether they have a mobile phone",
    ("education", "Primary or less"): "has primary education or less",
    ("education", "Secondary"): "has secondary education",
    ("education", "Tertiary"): "has tertiary education",
    ("education", "Unknown"): "did not state an education level",
    ("work", "In workforce"): "is in the workforce",
    ("work", "Out of workforce"): "is out of the workforce",
    ("work", "Unknown"): "did not state whether they work",
    ("income", "Q1 (poorest)"): "is in the poorest fifth of households in their economy",
    ("income", "Q2"): "is in the second-poorest fifth of households in their economy",
    ("income", "Q3"): "is in the middle fifth of households in their economy",
    ("income", "Q4"): "is in the second-richest fifth of households in their economy",
    ("income", "Q5 (richest)"): "is in the richest fifth of households in their economy",
    ("income", "Unknown"): "did not state a household income",
}
GLOBAL_NUMERIC_PHRASES: dict[str, str] = {"age": "is {value} years old"}

TOP_K = 3
MIN_IMPACT = 0.05  # |log-odds| below this is noise, not a reason

# Never given as a reason. Country is market context, not something about the person
# (the bar is already per country; "barrier: lives in Tanzania" helps no one).
# Its SHAP value still counts in the score; it is just not listed.
CONTEXT_FEATURES = {"country", "economy"}


def phrase(feature: str, value: Any) -> str:
    if feature in NUMERIC_PHRASES:
        return NUMERIC_PHRASES[feature].format(value=int(value))
    return PHRASES[(feature, str(value))]


def phrase_global(feature: str, value: Any) -> str:
    if feature in GLOBAL_NUMERIC_PHRASES:
        return GLOBAL_NUMERIC_PHRASES[feature].format(value=int(value))
    return GLOBAL_PHRASES[(feature, str(value))]


def _join(parts: list[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


# --- SHAP ----------------------------------------------------------------------

class Explainer:
    """Per-feature contributions (log-odds) for the saved pipeline."""

    def __init__(self, pipe, features: list[str] | None = None):
        """`features`: the pipeline's input columns (default: Model A Africa's 9)."""
        self.features = list(features or schemas.MODEL_FEATURES)
        self.pre = pipe.named_steps["pre"]
        self.model = pipe.named_steps["model"]
        names = list(self.pre.get_feature_names_out())
        self.groups = self._group_columns(names)
        if hasattr(self.model, "booster_"):
            import shap  # imported here: slow import, only needed when explaining

            self.kind = "tree_shap"
            self._tree = shap.TreeExplainer(self.model, feature_perturbation="tree_path_dependent")
            self.base_value = float(np.ravel(self._tree.expected_value)[-1])
        elif hasattr(self.model, "coef_"):
            self.kind = "linear"
            self._coef = self.model.coef_.ravel()
            self.base_value = float(self.model.intercept_[0])
        else:
            raise TypeError(f"cannot explain a {type(self.model).__name__} (e.g. a calibrated model); "
                            "explain the uncalibrated winner instead")

    def _group_columns(self, names: list[str]) -> dict[str, list[int]]:
        """Map each original feature to the indexes of its transformed columns."""
        groups: dict[str, list[int]] = {f: [] for f in self.features}
        for i, name in enumerate(names):
            body = name.split("__", 1)[1]
            owner = next((f for f in self.features if body == f or body.startswith(f + "_")), None)
            if owner is None:
                raise ValueError(f"cannot map transformed column {name!r} to a feature")
            groups[owner].append(i)
        return groups

    def contributions(self, X: pd.DataFrame) -> pd.DataFrame:
        """One row per profile, one column per original feature (log-odds)."""
        Xt = self.pre.transform(X[self.features])
        if self.kind == "tree_shap":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)  # SHAP's LightGBM output-format notice
                sv = self._tree.shap_values(Xt)
            if isinstance(sv, list):  # older SHAP: [class0, class1]
                sv = sv[-1]
            sv = np.asarray(sv)
            if sv.ndim == 3:          # (n, m, classes)
                sv = sv[:, :, -1]
        else:
            sv = np.asarray(Xt) * self._coef
        return pd.DataFrame({f: sv[:, idx].sum(axis=1) for f, idx in self.groups.items()}, index=X.index)


def reasons(contrib: pd.Series, profile: dict[str, Any], k: int = TOP_K,
            phrase_fn=phrase) -> tuple[list[dict], list[dict]]:
    """Top-k positive and top-k negative reasons, strongest first."""
    rows = []
    for feature, impact in contrib.items():
        if feature in CONTEXT_FEATURES:
            continue
        if feature == "location_type" and profile.get("country") == "Tanzania":
            continue  # inverted flag in the Zindi data (EDA §3b): never a reason for TZ
        if abs(impact) < MIN_IMPACT:
            continue
        value = profile[feature]
        if isinstance(value, np.generic):
            value = value.item()
        rows.append({"feature": feature, "value": value, "phrase": phrase_fn(feature, value),
                     "impact": round(float(impact), 4)})
    pos = sorted((r for r in rows if r["impact"] > 0), key=lambda r: -r["impact"])[:k]
    neg = sorted((r for r in rows if r["impact"] < 0), key=lambda r: r["impact"])[:k]
    return pos, neg


def build_text(score: float, bar: float, country: str, positives: list[dict], negatives: list[dict],
               product: str, bar_policy: str = "per_country") -> str:
    """One paragraph for the score card. Score and bar shown on the 0–100 scale."""
    where = f" for {country}" if bar_policy == "per_country" else ""
    side = "at or above" if score >= bar else "below"
    # One decimal only when rounding would make score and bar look equal ("82 below 82").
    fmt = ".1f" if round(score * 100) == round(bar * 100) else ".0f"
    parts = [f"Inclusion score {score * 100:{fmt}}/100, {side} the bankable bar{where} ({bar * 100:{fmt}})."]
    if positives:
        parts.append("Signals that raise the score: the person " + _join([r["phrase"] for r in positives]) + ".")
    else:
        parts.append("No strong signals raise the score.")
    if negatives:
        parts.append("Main barriers: the person " + _join([r["phrase"] for r in negatives]) + ".")
    else:
        parts.append("No strong barriers.")
    parts.append(f"Suggested first product: {product}.")
    return " ".join(parts)


def explain_rows(explainer: Explainer, X: pd.DataFrame, scores: np.ndarray, bars: np.ndarray,
                 bar_policy: str = "per_country") -> list[dict[str, Any]]:
    """Explain many profiles at once (batch SHAP). Returns one dict per row."""
    contrib = explainer.contributions(X)
    out = []
    for (i, row), s, b in zip(X[schemas.MODEL_FEATURES].iterrows(), scores, bars):
        profile = row.to_dict()
        pos, neg = reasons(contrib.loc[i], profile)
        product = suggest_product(profile)
        out.append({"positives": pos, "negatives": neg, "suggested_product": product,
                    "text": build_text(float(s), float(b), profile["country"], pos, neg, product, bar_policy)})
    return out


def explain_rows_global(explainer: Explainer, X: pd.DataFrame, scores: np.ndarray, bars: np.ndarray,
                        economy_names: dict[str, str], bar_policy: str = "per_country") -> list[dict[str, Any]]:
    """explain_rows() for A-Global: Findex features, global phrases and product rule.
    The bar is per economy; the text names the economy ("bankable bar for Kenya")."""
    contrib = explainer.contributions(X)
    out = []
    for (i, row), s, b in zip(X[schemas.GLOBAL_FEATURES].iterrows(), scores, bars):
        profile = row.to_dict()
        pos, neg = reasons(contrib.loc[i], profile, phrase_fn=phrase_global)
        product = suggest_product_global(profile)
        name = economy_names.get(profile["economy"], profile["economy"])
        out.append({"positives": pos, "negatives": neg, "suggested_product": product,
                    "text": build_text(float(s), float(b), name, pos, neg, product, bar_policy)})
    return out
