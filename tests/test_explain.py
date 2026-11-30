"""Product rule personas (explain.suggest_product) and Step 7 SHAP explanations.

Job is checked before phone: a salaried nurse with a phone should get a salary
account, not a mobile wallet.
"""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from greenlend import explain, schemas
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



# --- Step 7: SHAP reasons and template text --------------------------------------

MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "model_a_africa.joblib"


@pytest.fixture(scope="module")
def pipe():
    if not MODEL.exists():
        pytest.skip("artifacts missing: run `make train`")
    return joblib.load(MODEL)


@pytest.fixture(scope="module")
def explainer(pipe):
    return explain.Explainer(pipe)


@pytest.fixture(scope="module")
def preset_frame():
    return pd.DataFrame([p["profile"] for p in PRESETS])


def test_every_category_value_has_a_phrase():
    for feature, values in schemas.CATEGORIES.items():
        for v in values:
            assert explain.phrase(feature, v), (feature, v)
    assert explain.phrase("age_of_respondent", np.int64(34)) == "is 34 years old"
    assert explain.phrase("household_size", 1) == "lives in a household of 1"


def test_contributions_cover_the_nine_features(explainer, preset_frame):
    c = explainer.contributions(preset_frame)
    assert list(c.columns) == schemas.MODEL_FEATURES
    assert sorted(i for idx in explainer.groups.values() for i in idx) == \
        list(range(sum(len(v) for v in explainer.groups.values())))  # every column mapped once


def test_shap_adds_up_to_the_model_score(explainer, pipe, preset_frame):
    """Summed per-feature contributions + base value = the model's log-odds."""
    c = explainer.contributions(preset_frame)
    p = pipe.predict_proba(preset_frame[schemas.MODEL_FEATURES])[:, 1]
    np.testing.assert_allclose(c.sum(axis=1) + explainer.base_value, np.log(p / (1 - p)), atol=1e-6)


def test_reasons_are_signed_sorted_and_capped(explainer, preset_frame):
    c = explainer.contributions(preset_frame)
    for i, row in preset_frame.iterrows():
        pos, neg = explain.reasons(c.loc[i], row.to_dict())
        assert len(pos) <= 3 and len(neg) <= 3
        assert all(r["impact"] > 0 for r in pos) and all(r["impact"] < 0 for r in neg)
        assert [r["impact"] for r in pos] == sorted((r["impact"] for r in pos), reverse=True)
        assert [r["impact"] for r in neg] == sorted(r["impact"] for r in neg)
        assert all(abs(r["impact"]) >= explain.MIN_IMPACT for r in pos + neg)
        assert all(r["feature"] not in explain.CONTEXT_FEATURES for r in pos + neg)


def test_tanzania_never_uses_location_as_a_reason(explainer):
    rows = pd.DataFrame([{**PRESETS[i]["profile"], "country": "Tanzania", "location_type": loc}
                         for i in range(len(PRESETS)) for loc in ("Rural", "Urban")])
    c = explainer.contributions(rows)
    for i, row in rows.iterrows():
        pos, neg = explain.reasons(c.loc[i], row.to_dict())
        assert "location_type" not in {r["feature"] for r in pos + neg}


def test_text_for_the_five_presets(explainer, pipe, preset_frame):
    scores = pipe.predict_proba(preset_frame[schemas.MODEL_FEATURES])[:, 1]
    out = explain.explain_rows(explainer, preset_frame, scores, np.full(len(scores), 0.75))
    for d, s, row in zip(out, scores, preset_frame.to_dict("records")):
        t = d["text"]
        assert t.startswith(f"Inclusion score {s * 100:.0f}/100")
        assert d["suggested_product"] in t
        assert "probab" not in t.lower() and "%" not in t      # ranking score, never a probability
        assert "because" not in t.lower()                        # LIMITS B3 wording
        for r in d["positives"] + d["negatives"]:
            assert r["phrase"] in t
    esther = out[[p["id"] for p in PRESETS].index("preset-esther")]
    assert esther["positives"][0]["feature"] == "job_type"


def test_build_text_without_reasons():
    t = explain.build_text(0.3, 0.6, "Rwanda", [], [], explain.GROUP_SAVINGS)
    assert "below the bankable bar for Rwanda (60)" in t
    assert "No strong signals raise the score." in t and "No strong barriers." in t


def test_close_score_and_bar_are_not_shown_as_equal():
    t = explain.build_text(0.8235, 0.8237, "Kenya", [], [], explain.MOBILE_WALLET)
    assert t.startswith("Inclusion score 82.3/100, below the bankable bar for Kenya (82.4)")


# --- A-Global (Step 13 item 5) ------------------------------------------------------

def test_every_global_category_value_has_a_phrase():
    for col, values in schemas.GLOBAL_CATEGORIES.items():
        for v in values:
            assert explain.phrase_global(col, v)
    assert explain.phrase_global("age", 41) == "is 41 years old"
    # No "%" in any phrase: it reads like a probability, and the LLM guardrail bans it.
    assert not any("%" in p for p in explain.GLOBAL_PHRASES.values())
    assert not any("%" in p for p in explain.PHRASES.values())


@pytest.mark.parametrize("work, phone, product", [
    ("In workforce", "Yes", "Micro-loan (via mobile money)"),
    ("In workforce", "No", "Micro-loan"),
    ("Out of workforce", "Yes", "Mobile-money wallet / savings"),
    ("Unknown", "Unknown", "Group savings (chama) onboarding"),
])
def test_global_product_rule(work, phone, product):
    assert explain.suggest_product_global({"work": work, "phone": phone}) == product
    assert product in explain.PRODUCTS
