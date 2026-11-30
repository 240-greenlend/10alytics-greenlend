# GreenLend Copilot — Step-by-Step Build Guide

The steps follow the order of [PLAN.md](PLAN.md): **Must → Should → Nice**. Finish each step's **✅ Done when** check before moving on. Steps marked 🔀 can run in parallel with the step before them if another person is free.

| Phase | Steps | Goal |
|---|---|---|
| 0 · Setup | 0–1 | Everyone can run the repo |
| 1 · Must-have (A-Africa) | 2–11 | Deployed demo: score a profile + priority cohorts |
| 2 · Should-have | 12–14 | Green 2×2 (country), A-Global, fairness in the UI |
| 3 · Nice-to-have | 15–17 | Country Lens map, synthetic firm demo, LLM |
| 4 · Ship | 18–20 | Docs, pitch, submit |

> 🔒 **Data policy:** no raw or row-level data in git. `dataset/` and `data/processed/` are gitignored. `artifacts/` uses an explicit allow-list: `model_a_*.joblib`, `*.json`, `green_matrix_country.parquet`, `country_clusters.parquet`, `priority_cohorts.parquet`. Every committed table has a `data_source` column, and cohorts with fewer than 20 people are suppressed. `tests/test_data_policy.py` enforces this. Before writing a committed table, call `greenlend.data_policy.check_table()`. No Git LFS. Run `make check-data` after downloading (README → "Get the data").

> ⏱ **Cut-rule checkpoint after Step 11.** If it isn't done by ~70% of build time, skip to Step 18.

### Three rules that apply to every step
1. **One operating point: `bankable_bar`.** It is defined in Step 5 and used everywhere: segment, priority list, fairness, X%. The F1-optimal threshold is reported for reference only.
2. **The model output is an "Inclusion score", not a probability.** `scale_pos_weight` and `class_weight="balanced"` push scores upward, so 0.7 does not mean a 70% chance. Name it `inclusion_score` in code, the API and the UI, show it on a 0–100 scale, and say it is for ranking. (Optional upgrade in Step 5: drop reweighting and calibrate.)
3. **The UI still works if the API is asleep.** Scoring logic lives in `greenlend.service`. The API is a thin wrapper around it, and the UI falls back to calling it in-process (Step 10).

---

## Phase 0 · Setup

### Step 0 — Kickoff checks (30 min, whole team)
1. Confirm the **submission deadline, format**, and whether repo updates are allowed during voting.
2. Check whether the official case study provides its own data.
3. Fill in workstream owners in PLAN.md §5. Pick who presents.
4. ~~**Enterprise Surveys:** check the microdata request status~~ ✅ **2026-11-29:** we have microdata for 6 countries. **B-1 chosen**; codes in [docs/es_codebook.md](docs/es_codebook.md).
5. Open the Findex 2025 codebook: find the **phone-ownership** variable (`con*`) and the missing-value codes.

✅ **Done when:** deadline written at the top of PLAN.md; owners filled in; B plan chosen.

### Step 1 — Repo skeleton and environment (45 min, one person)
```bash
cd 10alytics-greenlend
python3.12 -m venv .venv && source .venv/bin/activate   # any Python ≥ 3.11
# macOS only: LightGBM needs OpenMP →  brew install libomp
mkdir -p src/greenlend app/pages data/processed artifacts notebooks tests docs
touch src/greenlend/__init__.py
```

`requirements.txt`
```
pandas>=2.2
pyarrow
openpyxl
pandera>=0.20
scikit-learn>=1.5
lightgbm>=4.3
shap>=0.45
joblib
fastapi>=0.110
uvicorn[standard]
pydantic>=2.6
streamlit>=1.35
plotly>=5.20
requests
httpx
pytest
```

`pyproject.toml` (minimal, so `import greenlend` works everywhere)
```toml
[project]
name = "greenlend"
version = "0.1.0"
[tool.setuptools.packages.find]
where = ["src"]
```

`.gitignore`
```
.venv/
__pycache__/
dataset/
*.ipynb_checkpoints
.env
.streamlit/secrets.toml
artifacts/decisions.sqlite
```

```bash
pip install -r requirements.txt && pip install -e .
pip install -r requirements-dev.txt          # notebooks only: matplotlib, jupyterlab, nbconvert
git add . && git commit -m "Project skeleton"
# create the GitHub repo and push
```

`Makefile` (one command per stage)
```make
etl:      ; python -m greenlend.etl_zindi
train:    ; python -m greenlend.train_a --model africa
pipeline: etl train
api:      ; uvicorn greenlend.api:app --reload
ui:       ; streamlit run app/Home.py
test:     ; pytest -q
```

✅ **Done when:** a teammate can clone, run `pip install -r requirements.txt && pip install -e .`, and `python -c "import greenlend"` works.

---

## Phase 1 · Must-have: A-Africa end to end

### Step 2 — Shared schemas (`src/greenlend/schemas.py`)
Keep one list of categories, used by both Pandera and Pydantic. Values come from `dataset/Financial_Inclusion_in_Africa_VariableDefinitions.csv`. **Copy the exact spellings from the CSV**, including typos such as "Dont know".

```python
COUNTRIES = ["Kenya", "Rwanda", "Tanzania", "Uganda"]
LOCATION = ["Rural", "Urban"]
YES_NO = ["Yes", "No"]
RELATIONSHIP = ["Head of Household", "Spouse", "Child", "Parent",
                "Other relative", "Other non-relatives"]   # "Dont know" is in the docs but never in the data
MARITAL = ["Married/Living together", "Divorced/Seperated", "Widowed",
           "Single/Never Married", "Dont know"]
EDUCATION = ["No formal education", "Primary education", "Secondary education",
             "Vocational/Specialised training", "Tertiary education", "Other/Dont know/RTA"]
JOB = ["Farming and Fishing", "Self employed", "Formally employed Government",
       "Formally employed Private", "Informally employed", "Remittance Dependent",
       "Government Dependent", "Other Income", "No Income", "Dont Know/Refuse to answer"]

CAT_FEATURES = ["country", "location_type", "cellphone_access",
                "relationship_with_head", "marital_status", "education_level", "job_type"]
NUM_FEATURES = ["household_size", "age_of_respondent"]
AUDIT_ONLY = ["gender_of_respondent"]   # never a model input
TARGET = "bank_account"
```

Check the real values against these lists in a notebook cell: `df[col].unique()`.

✅ **Done when:** every unique value in Train appears in the lists.

### Step 3 — Zindi ETL (`src/greenlend/etl_zindi.py`)
1. Read `dataset/Financial_Inclusion_in_Africa_Train.csv`.
2. Strip whitespace from strings. Map `bank_account` Yes/No → 1/0.
3. Validate with a Pandera `DataFrameSchema`:
   - categories with `pa.Check.isin(LIST)`
   - `age_of_respondent` 16–100
   - `household_size` 1–30
   - `uniqueid` unique **within each country**. Zindi ids repeat across countries, so build the key `profile_id = country + "_" + uniqueid`.
4. Write `data/processed/zindi_clean.parquet`.
5. **Don't encode here.** Encoding lives inside the model pipeline (Step 5), so the API reuses it.

`tests/test_etl.py`: run the ETL on a 200-row sample; assert the schema passes, there are no nulls in features, the target is in {0, 1}, and `profile_id` is unique.

✅ **Done when:** `make etl` writes the parquet and `pytest` passes.

### Step 4 — Quick EDA (`notebooks/01_eda_zindi.ipynb`, 1h max) 🔀
- Account rate by country, location, phone access, education, job, gender.
- Age distribution by account status.
- Save 2–3 charts to `docs/` for the slides (e.g. "account rate by education").

- **Data policy:** print aggregates only, never `df.head()` or `df.sample()`, so the saved outputs are safe to commit.

✅ **Done when:** 3 slide-ready charts plus 3 written observations.

> **Done (2026-11-28):** `notebooks/01_eda_zindi.ipynb`; charts `docs/eda_account_by_{education,job,country_location}.png`. Key findings that change later steps:
> - Tanzania's urban/rural flag looks inverted.
> - `job_type` is coded differently per country (TZ/UG have no farming or government jobs).
> - The gender gap of 8.3 pts persists within every education level.
>
> See the notebook's "Implications" table.

### Step 5 — Baseline + LightGBM (`src/greenlend/train_a.py`)
```python
pre = ColumnTransformer([
    ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=30), CAT_FEATURES),   # rare levels → "infrequent" (EDA §5)
    ("num", "passthrough", NUM_FEATURES),
])
logreg = Pipeline([("pre", pre), ("model", LogisticRegression(max_iter=2000, class_weight="balanced"))])
lgbm   = Pipeline([("pre", pre), ("model", LGBMClassifier(
            n_estimators=400, learning_rate=0.05, num_leaves=31,
            scale_pos_weight=(y==0).sum()/(y==1).sum(), random_state=42))])
```

1. **Hold-out split:** 20%, stratified on `bank_account` × `country` (build a combined string column for `stratify=`).
2. **5-fold StratifiedKFold CV** on the remaining 80% for each model. Report the mean ± std of:
   - `average_precision_score` (PR-AUC)
   - `roc_auc_score`
   - **recall@10%**: sort by score, take the top 10%, and compute the share of all positives captured
3. Refit the winner on the full 80% and evaluate once on the hold-out.
4. **Operating point: `bankable_bar`.** Get out-of-fold scores on the 80% with `cross_val_predict(..., method="predict_proba")[:, 1]`. Then `bankable_bar = median(oof[y == 1])`, meaning "scores at least as high as a typical account holder". Save it. **This is the only threshold the product uses** (Steps 6, 9, 10). Also report the F1-optimal threshold under `reference_only`, but don't use it anywhere.
5. **Fairness at `bankable_bar`:** on the hold-out, flag people with `score >= bankable_bar`. By `gender_of_respondent`, `location_type`, and gender × location, report:
   - flag rate (share flagged)
   - recall (share of account holders flagged)
   - precision
   - for the unbanked only: share flagged as "underserved but likely", which is X% per group

   Flag any recall gap above 10 points. These are the numbers the product actually produces.
6. **Score semantics.** With reweighting, the output is an **inclusion score for ranking**, not a probability. Name it `inclusion_score` everywhere. Add a calibration check to `metrics.json`: mean score vs the actual account rate in 10 score bins, so the gap is documented.
   - *Optional upgrade (only if time allows):* drop `scale_pos_weight` / `class_weight`, wrap the model in `CalibratedClassifierCV(method="isotonic", cv=5)`, and check that PR-AUC barely changes (it's a ranking metric). Only then may the UI say "estimated probability".
7. Write `artifacts/metrics.json`:
```json
{"model_version": "africa-2026-11-29-01",
 "score_type": "inclusion_score_uncalibrated",
 "logreg": {"pr_auc": 0.0, "roc_auc": 0.0, "recall_at_10": 0.0},
 "lgbm":   {"pr_auc": 0.0, "roc_auc": 0.0, "recall_at_10": 0.0},
 "holdout": {...}, "base_rate": 0.141,
 "bankable_bar": 0.0,
 "reference_only": {"f1_threshold": 0.0},
 "fairness_at_bankable_bar": {"gender": {...}, "location": {...}, "gender_x_location": {...}},
 "calibration_bins": [{"bin": 1, "mean_score": 0.0, "account_rate": 0.0}]}
```

✅ **Done when:** LightGBM beats LogReg on PR-AUC (or you can explain why not), `bankable_bar` is saved, and the fairness table is computed at `bankable_bar`.

> **Code ready (2026-11-28):** `src/greenlend/train_a.py`, `tests/test_train_a.py`, `make train` / `make train-quick`. How to run it and read the results: [docs/TRAINING.md](docs/TRAINING.md).

### Step 6 — Out-of-fold scores, priority list (local) + priority cohorts (deployed) (`src/greenlend/priority.py`) ✅ Done 2026-11-28

> **Run:** `make priority` (after `make train`; `make pipeline` runs etl → train → priority). `make train` rewrites `metrics.json`, so always rerun `make priority` after it.
>
> **Results (reference run, seed 42):**
> - OOF over all 23,524 rows (5-fold LightGBM): PR-AUC 0.575.
> - **X% = 7.0%** of the unbanked look bankable (1,406 of 20,212) with the **per-country bar** (5.9% with one global bar). Same as the hold-out 7.0%.
> - By country: Kenya 8.8% · Rwanda 10.0% · Tanzania 2.6% · Uganda 4.0% (with one global bar, Kenya was 15.4% and dominated the top cohorts).
> - Sensitivity (OOF X%): p25 25.7% · p50 7.0% · p75 1.4%.
> - Cohorts: 81 kept, 36 suppressed (< 20 people) = 228 people (1.1% of the unbanked). `education_level` as the 4th key would suppress 0.6%, but `job_type` is kept because it matches the API filter `job`.
> - Top cohorts by reach: `RW-Rural-Yes-Farming_and_Fishing` (2,822 unbanked, 6.4%), `RW-Rural-Yes-Self_employed` (292, 49%), `KE-Urban-Yes-Self_employed` (291, 37%).
> - Tests: `tests/test_priority.py`.
1. Run `cross_val_predict(lgbm, X_all, y_all, cv=5, method="predict_proba")[:, 1]` over **all of Train**. Every person then gets a score from a model that never saw them.
2. **Reuse `bankable_bar` from Step 5.** Don't recompute it here, so the list, the fairness table and the API all use the same bar. It must come from the **same training run** as the deployed `model_a_africa.joblib` (`metrics.json → bankable_bar_source`, `bankable_bar_check.ok`); `tests/test_service.py` re-checks it by scoring all of Train with the deployed model.
3. Flag people who "look bankable": `y == 0` and `oof >= bankable_bar`.
4. **X% = flagged / len(y == 0)** → the "share of the unbanked who look bankable" statistic. Also compute it per country.
5. **Per-person list (local only, never deployed):** `artifacts/priority_list.parquet` with `profile_id`, `country`, `gender`, `location`, `inclusion_score`, `explanation_text`, `suggested_product`, sorted by score within each country. No raw feature columns. It is gitignored and used only in local runs and the demo video.
6. **Priority cohorts (committed, deployed):** `artifacts/priority_cohorts.parquet`. Group the **unbanked** by `country × location_type × cellphone_access × job_type`. If too many cohorts get suppressed, use `education_level` instead of `job_type`; pick one and note it in `metrics.json`. One row per cohort:

   | Column | Meaning |
   |---|---|
   | `cohort_id` | e.g. `KE-Rural-Yes-Self_employed` |
   | `country`, `location_type`, `cellphone_access`, `job_type` | cohort keys |
   | `n_unbanked` | unbanked people in the cohort |
   | `share_look_bankable` | X% inside the cohort, stored as a **share in [0, 1]** (e.g. `0.21`, never `21.0`): share with `oof >= bankable_bar`. The service refuses to start if it is outside [0, 1]. |
   | `avg_score` | mean `inclusion_score`, **0–1** |
   | `suggested_product` | product rule (Step 7) applied to `representative_profile` |
   | `representative_profile` | JSON string with one value per model feature: **mode** for categorical features, **rounded median** for `age_of_respondent` / `household_size`. It's a typical profile, not a real person. |
   | `data_source` | `"zindi_financial_inclusion_africa"` |

   - **Suppress every cohort with `n_unbanked < 20`** (drop the row) and record how many people were suppressed.
   - Before writing, assert `check_table(cohorts) == []`.
   - Rank cohorts by `share_look_bankable × n_unbanked` (estimated reachable people) for the default sort.

✅ **Done when:** X% is plausible overall and per country (not 0% and not 90%), `priority_cohorts.parquet` passes `check_table`, and the share of people in suppressed cohorts is reported.

### Step 7 — SHAP + template explanations (`src/greenlend/explain.py`) ✅ Done 2026-11-28

> **Done:** `Explainer(pipe)` (TreeExplainer rebuilt at startup; a LogReg winner is explained with coef × value) → per-feature log-odds, which add up exactly to the model's raw score (tested). Top 3 ± reasons with |impact| ≥ 0.05; phrases for every category value. `service.explain()` is real (`source: "template"`, `stubs == []`), about 7 ms per profile after a ~3 s startup. `make priority` precomputes `explanation_text` for the local list. Tests: `tests/test_explain.py`.
>
> **Changes vs the plan below:**
> - Wording is "Signals that raise the score: … Main barriers: …", not "Prioritised because…" (LIMITS B3: correlation, not cause).
> - `country` is never listed as a reason. It is market context, and the bar is already per country.
> - If score and bar round to the same number, both are shown with one decimal (e.g. "82.3 … bar (82.4)").
> - The local list uses the deployed model's SHAP reasons with the person's out-of-fold score. Reasons and score come from slightly different models; that is acceptable for a local demo list.
1. `explainer = shap.TreeExplainer(pipe.named_steps["model"])`; get `X_t = pipe.named_steps["pre"].transform(X)`.
2. `sv = explainer.shap_values(X_t)`. Some SHAP versions return a list for binary models; if so, take `sv[1]`.
3. **Map one-hot columns back to the original features** by summing the SHAP values of every column whose name starts with `cat__{feature}_`. You get one value per original feature.
4. Build a phrase map (feature, value) → words, e.g.:
```python
PHRASES = {
  ("cellphone_access", "Yes"): "has access to a mobile phone",
  ("location_type", "Rural"): "lives in a rural area",
  ("education_level", "No formal education"): "has no formal education",
  ("job_type", "Formally employed Private"): "has formal private-sector employment",
  # ... one per value of every feature; numeric ones get a template, e.g. "is {age} years old"
}
```
5. Text: *"Prioritised because the person {top 3 positive}. Main barriers: {top 3 negative}. Suggested product: {product}."*
   - **Tanzania:** its urban/rural flag looks inverted (EDA §3b), so never phrase `location_type` as a reason for TZ profiles. Skip it in the template and use the next feature.
6. Product rules (simple, ordered, first match wins):
   **Job before phone** (already in `src/greenlend/explain.py`, tested in `tests/test_explain.py`):
   - formally employed → **basic bank account + salary account**
   - farming → **agri input loan**; self-employed → **micro-loan**; add **(via mobile money)** if they have a phone
   - phone → **mobile-money wallet / savings**
   - otherwise → **group savings (chama) onboarding**
7. **Rebuild the explainer at service startup** from the saved model: `TreeExplainer(model)` with no background data (`feature_perturbation="tree_path_dependent"`). It's cheap for trees, and it means no explainer file needs committing (the allow-list only admits `model_a_*.joblib`).
8. **Precompute explanations** for the local per-person list (Step 6.5): store only `explanation_text` and `suggested_product`, then drop the raw features. Cohorts don't store explanations, because the UI explains their `representative_profile` live.

✅ **Done when:** `explain(profile)` returns `{positives, negatives, text, suggested_product}` for 5 hand-picked profiles, and the sentences read naturally.

### Step 8 — Artifacts + manifest ✅ Done 2026-11-29

> **Done:**
> - `src/greenlend/artifacts.py`: `finalize()` runs at the end of `train` and of `priority`. It writes `manifest.json → artifacts` (sha256 + bytes of every committed artifact) and `environment` (Python, scikit-learn, LightGBM, numpy, pandas, SHAP, joblib versions). It also checks the size budget (≤ 25 MB per file, ≤ 50 MB total) and `check_table` on every committed parquet. `verify()` detects stale or edited artifacts.
> - **Pinned versions:** `requirements.txt` and `requirements-dev.txt` use `==`; `.python-version` is 3.12; `packages.txt` (`libgomp1`) is for Linux/Streamlit Cloud. The service warns at startup if scikit-learn or LightGBM differ from the saved model; `/health` shows `environment_ok` and `version_mismatches`.
> - `tests/test_artifacts.py`: the manifest matches the files; one `model_version` across metrics, priority and manifest (so train → priority ran in order); versions and pins match the saved model; the allow-list in code equals `.gitignore`; local-only files are ignored; the budget holds.
> - `make verify` (`scripts/verify_pipeline.py`) reruns train + priority in a temp folder. Result: the model, the cohorts and the metrics are reproduced exactly.
> - Committed artifacts total 1.4 MB.

Save to `artifacts/`:
- `model_a_africa.joblib`: the whole `Pipeline`
- `metrics.json`
- `priority_cohorts.parquet` (committed, passes `check_table`)
- `priority_list.parquet` (local only, gitignored)
- `manifest.json`: **already exists**, and its `data` section holds the sha256 of every raw file (checked by `scripts/check_data.py`). Training must **merge** into the `models` key and never overwrite the file:
```json
{"data": {"dataset/Financial_Inclusion_in_Africa_Train.csv": {"sha256": "...", "bytes": 0, "source": "...", "downloaded": "..."}},
 "models": {"africa": {"model_version": "africa-2026-11-29-01", "trained_at": "...",
                       "trained_on": ["dataset/Financial_Inclusion_in_Africa_Train.csv"],
                       "score_type": "inclusion_score_uncalibrated", "bankable_bar": 0.0,
                       "artifacts": ["model_a_africa.joblib", "metrics.json"]}}}
```
Commit only the allow-listed artifacts (see the data policy at the top). `make test` runs `tests/test_data_policy.py` over every tracked parquet. Also check that the total size is under ~50 MB.

✅ **Done when:** `make pipeline` from a clean checkout recreates every artifact.

### Step 9 — Service layer + FastAPI (`src/greenlend/service.py`, `api.py`) ✅ Done (PRs #3, #17)
**9a. `service.py`: all the logic, no web code.** Both the API and the UI (in fallback mode) import it, so they always give the same answer.
```python
class GreenLendService:
    def __init__(self, artifact_dir="artifacts"): ...      # load model, manifest, cohorts once; build TreeExplainer
    def score(self, profile: dict) -> dict: ...             # {inclusion_score, segment, model_version, data_source}
    def explain(self, profile: dict) -> dict: ...           # score fields + Step 7 explanation
    def cohorts(self, country=None, location=None, phone=None, job=None, limit=50) -> list[dict]: ...
    def presets(self) -> list[dict]: ...                    # "Amina's customers" sample profiles
    def health(self) -> dict: ...

@functools.lru_cache
def get_service() -> GreenLendService: ...
```
- `inclusion_score` is returned on a 0–1 scale (the UI shows ×100). The segment is `"underserved_likely"` if `inclusion_score >= bankable_bar`, `"low"` otherwise. `"banked_like"` only applies to the priority list, where account status is known.

**9b. `api.py`: a thin wrapper.**
1. Pydantic `ProfileIn`: one `Literal[...]` field per category list from `schemas.py`, plus `age_of_respondent: int = Field(ge=16, le=100)`, `household_size: int = Field(ge=1, le=30)`, and `model: Literal["africa", "global"] = "africa"`. Gender is not a field, and `model_config = ConfigDict(extra="forbid")` makes any extra key (gender included) a 422.
2. At startup (lifespan handler), call `get_service()`.
3. Each endpoint (PLAN.md §5) validates input and then calls one service method:
   - `GET /health` → `{status, model_versions, artifact_hash, artifacts, bankable_bar, bankable_bar_source, stubs}` (hash covers model + metrics + cohorts)
   - `POST /score` → `{inclusion_score, score_type: "ranking_score", segment, model_version, data_source}`
   - `POST /explain` → the score fields plus the explanation, with `source: "template"`
   - `GET /cohorts?country=&location=&phone=&job=&limit=50` → rows of `priority_cohorts.parquet` (no per-person endpoint exists)
   - `GET /presets` → the hand-made sample profiles
   - `POST /decisions` → append to SQLite `artifacts/decisions.sqlite` (gitignored)
4. Add CORS middleware (allow all origins; fine for the demo).

`tests/test_api.py` with `fastapi.testclient.TestClient`:
- `/health` returns 200
- a valid profile returns 200 and 0 ≤ `inclusion_score` ≤ 1
- `service.score(p)` equals the `/score` response for the same profile (API and fallback agree)
- `job_type: "Astronaut"` returns 422
- a request that includes `gender_of_respondent` returns **422** (blocked at the API; the service also strips it, see docs/api_contract.md §3)
- `/cohorts?country=Kenya` returns only Kenya cohorts, all with `n_unbanked >= 20`
- every `representative_profile` from `/cohorts` is accepted by `/explain` (valid `ProfileIn`)

✅ **Done when:** `make api` works, `/docs` shows every endpoint, and `make test` passes.

### Step 10 — Streamlit UI, pages 1–2 (`app/`) ✅ Done (PRs #11, #13, #19, #22, #23)
- `app/Home.py`: title, one-line pitch, Amina persona card, links to the pages, and a footer with `model_version` from `/health`.
- `app/api_client.py`: **API first, in-process fallback.** Render's free tier sleeps, and the first request after a nap can take longer than any sensible timeout, so the UI must never wait on it.
```python
from greenlend.service import get_service

def call(method: str, **kwargs) -> tuple[dict, str]:
    """Return (result, mode) where mode is "api" or "local"."""
    if API_URL and not st.session_state.get("api_down"):
        try:
            r = requests.request(..., timeout=(3, 8))   # connect 3 s, read 8 s
            r.raise_for_status()
            return r.json(), "api"
        except requests.RequestException:
            st.session_state["api_down"] = True        # stop retrying for this session
    return getattr(get_service(), method)(**kwargs), "local"
```
  - On app start, send a background `GET /health` (a thread, don't wait for it) to wake Render. A "Retry API" button in the sidebar clears `api_down`.
  - Show the mode in the footer: "Served by API" or "Local mode (API asleep)". Never fail silently, never block.
  - In local mode, decisions are saved only to `st.session_state` and the CSV download.
  - Validate inputs with the same Pydantic `ProfileIn` before calling the service, so local mode rejects bad input just like the API.
- `pages/1_Score_a_Profile.py`:
  - **"Amina's customers" presets:** 3–5 one-click buttons that fill the form. Keep them in `src/greenlend/presets.py`: **hand-made, not copied from the dataset**, each with a name and a one-line story, e.g.
    - "Wanjiru, 34, Nairobi trader": urban, phone, self-employed, secondary education
    - "Joseph, 52, rural farmer": rural, no phone, farming, primary education
    - "Grace, 23, student with phone": urban, phone, no income, tertiary education
    - "Daniel, 41, informal worker": rural, phone, informally employed
    - "Esther, 29, salaried nurse": urban, phone, formally employed government
  - form with select boxes from `schemas.py` → `call("explain", ...)`
  - result: **"Inclusion score: 72 / 100"** with the caption *"Ranking score: higher = more like current account holders. Not a probability."* Then a segment badge, positive and negative reasons as two columns, and the suggested product
  - avoid a probability gauge or any "%" next to the score (unless the calibrated upgrade in Step 5 was done)
  - **Accept / Edit / Reject** buttons. Edit opens a `st.text_area` prefilled with the text. Each button POSTs `/decisions` and also appends to `st.session_state.decisions`, offered via `st.download_button` as CSV.
- `pages/2_Priority_Portfolio.py`: **segments for outreach campaigns, not individuals**
  - filters for country, location, phone access, job → `call("cohorts", ...)`
  - headline metric: **"X% of the unbanked in this sample look bankable"**
  - cohort table: keys, `n_unbanked`, `share_look_bankable` (shown as %), `avg_score` (×100), `suggested_product`, sorted by estimated reachable people
  - **clicking a cohort** sends its `representative_profile` to `call("explain", ...)` and shows the live inclusion score and SHAP reasons, so the page stays interactive on the deployed app
  - caption: "Cohorts with fewer than 20 people are hidden. Source: Zindi Financial Inclusion in Africa."
  - expander with the fairness table from `metrics.json` (computed at `bankable_bar`)
  - the per-person list appears **only in local runs** (if `priority_list.parquet` exists) and is never deployed

✅ **Done when:** the full demo story (preset → score → Accept → cohorts → click → explanation) works against the local API **and** with the API stopped (local mode).

### Step 11 — Deploy ⛳ (must-have checkpoint) ✅ Live 2026-11-30 (API on Render, public UI on Streamlit Cloud)
**API on Render**
1. Add `render.yaml`:
```yaml
services:
  - type: web
    name: greenlend-api
    env: python
    buildCommand: pip install -r requirements.txt && pip install -e .
    startCommand: uvicorn greenlend.api:app --host 0.0.0.0 --port $PORT
    envVars:
      - key: ARTIFACT_DIR
        value: artifacts
      - key: LLM_ENABLED
        value: "false"
```
2. In Render, create a new Blueprint from the GitHub repo and wait for the build. Open `https://<name>.onrender.com/health`.

**UI on Streamlit Cloud**
1. Create a new app from the repo with main file `app/Home.py`.
2. Under Secrets, add `API_URL = "https://<name>.onrender.com"`.
3. Streamlit Cloud installs from `requirements.txt`. Make sure `greenlend` can be imported, either with `-e .` as the last line of `requirements.txt` or by adding `src` to `sys.path` in `Home.py`.
4. The local fallback runs LightGBM inside Streamlit Cloud, which is Linux. Add a `packages.txt` with `libgomp1` (the OpenMP runtime) at the repo root. The committed artifacts (model, JSON, `priority_cohorts.parquet`, `country_clusters.parquet`) let the UI work without the API. The per-person list is never deployed.

**Verify:**
- Open the UI on a phone over mobile data (not office Wi-Fi), score a profile and click Accept.
- Suspend the Render service (or set a wrong `API_URL`), reload, and check that scoring still works with the "Local mode" footer.

✅ **Done when:** both public URLs are in the README and the phone test passes. **The must-have is done.**

---

## Phase 2 · Should-have

### Step 12 — Component B from ES microdata (`src/greenlend/etl_es.py`, `green.py`) · Refilwe

> **Changed 2026-11-29:** we now have ES **microdata** for 6 countries (4,302 firms), so this step builds the 2×2 per firm (B-1) instead of from published country aggregates (B-2). Read [docs/es_codebook.md](docs/es_codebook.md) first: it lists the real codes, the two survey layouts and the weighted first look. Formulas: PLAN.md §2.5.

> **Code ready (2026-11-29), switched to B-1 (firm microdata):** `src/greenlend/green.py`, `src/greenlend/etl_es.py`, `tests/test_green.py`, `tests/test_etl_es.py`, `make green`. Needs `dataset/es-<Country>-<year>-full-data.dta` (Kenya 2025, Uganda 2025, Tanzania 2023, Rwanda 2023, Ghana 2023; `--all` adds non-African rounds). Writes `artifacts/green_matrix_country.parquet` + `artifacts/green_checks.json` and adds both to `manifest.json → artifacts`. The firm-level table goes to `data/processed/es_firms.parquet` (local only).
>
> **What changed vs the plan:**
> - **Reduced Green Score:** `ge7` (monitors CO2) 0.35, `ge8d` (energy-management measures) 0.35, and **electricity intensity** 0.30 (annual cost ÷ sales; `n2b` in 2023, `c32b` × 12 in 2025, percentile within country × sector, inverted). `ge8b` / `ge7b` aren't in these rounds. Minimum 2 of 3 green items.
> - **Strictly above the median counts as high.** (Before electricity intensity was added, the green median was 0.)
> - **Each country counts equally:** `wstrict` is rescaled per country (raw weights put ~80% on Tanzania + Uganda).
> - Credit and application codes differ by round (2023 `k82` / `k162`; 2025 `k82a`+`k82b` / `k162a`+`k162b`); mapped per file.
>
> **Results (with electricity intensity, 5 African countries, 3,300 firms, 47 dropped):**
> - **Y% = 23.2%** of firms are "Priority for green lending" (21.3% with equal weights). The first run, with 2 green items, gave 17.3%.
> - ±20% weight sensitivity: max 1.9% of firms switch quadrant (target < 10%). PC1 agrees with the weights (loadings 0.70 / 0.70 / 0.15).
> - By country (share of firms in Priority): Tanzania 45.1% · Uganda 25.7% · Kenya 17.3% · Ghana 15.0% · Rwanda 13.6%.

0. **Get the data:** the six `dataset/es-<Country>-<year>-full-data.dta` files (not in git). `make check-data` must say `OK` for all of them; their hashes are already in `manifest.json`.
1. **`etl_es.py`** reads each `.dta` with `pd.read_stata(..., convert_categoricals=False)` and keeps the raw codes.
   - Turn negative codes (−5 … −9) into NA.
   - Harmonise the two layouts:
     - `has_credit`: 2023 `k82 ∈ {1,2,3}`; 2025 `k82a == 1 or k82b == 1`
     - `applied`: 2023 `k162 ∈ {1,2,3}`; 2025 `k162a == 1 or k162b == 1`
     - `elec_cost_annual`: 2023 `n2b`; 2025 `c32b × 12`
     - `solar`: `c43`, 2025 layout only, otherwise NA
   - Add `country`, `iso3`, `survey_year` (from the file name), `layout`, `sector = a4a`, `size_class = a6a`, `wstrict`.
   - Validate with Pandera, then write `data/processed/es_firms.parquet` (**local only**: it is under `data/processed/`).
   - Add a `make etl-es` target and `tests/test_etl_es.py`. The tests check that both layouts give the same columns and that row counts match the codebook (KEN 1,024 · UGA 605 · RWA 358 · TZA 600 · GHA 713 · PHL 1,002).
2. **`green.py`:** implement PLAN.md §2.5 **once**.
   - Finance Gap from 4 items; Green Score from 3 items (`ge7` 0.35, `ge8d` 0.35, electricity intensity 0.30). `ge7b` / `ge8b` don't exist in these rounds.
   - Rescale weights when items are missing; minimum 3/4 finance items and 2/3 green items.
   - Weights: `wstrict` rescaled so each country sums to 1. Quadrant: **pooled** weighted median; strictly above counts as high.
   - `ge3` is not used.
3. **Checks** → `artifacts/green_checks.json`:
   - PC1 loadings vs the weights
   - ±20% weight sensitivity: % of firms that change quadrant
   - Y% with equal weights
   - firms dropped for missing items
   - Y% by size class
4. **Y% = weighted share of firms in "Priority for green lending"**: pooled, and per country in the country table.
5. **Aggregates (the only B files in git):**
   - `artifacts/green_matrix_country.parquet`: one row per country, columns `country, iso3, survey_year, n_firms, finance_gap, green_score, quadrant, share_priority_firms, share_conditions_firms, share_partners_firms, share_monitor_firms, data_source` (`"es_microdata"`).
   - `artifacts/green_checks.json`: Y%, PCA, sensitivity, weights, per-country Y%.
   - Before writing: `check_table(df) == []`. Both files are registered in `manifest.json → artifacts`.
6. API: `GET /firms/matrix?country=` (Ramsey) returns the rows of `green_matrix_country.parquet`. There is no firm-level endpoint.

✅ **Done when:** Y% (per country) and the sensitivity results exist; `green_matrix_country.parquet` passes `check_table`; every row has `data_source`; no firm-level file is tracked by git.

### Step 13 — A-Global on Findex 2025 ✅ Done (items 1–4 PR #9, item 5 PR #16)

> **Done (branch `step13/A-Global-Findex`):**
> - `etl_findex.py` (`make etl-findex`) reads **only** 13 raw columns, so no account-derived column can leak. Output: 144,090 rows, **140 economies**, nothing dropped (`data/processed/findex_clean.parquet`, local).
>   - Codes were confirmed from the data: `urbanicity` 1 Rural / 2 Urban, `con1` 1 Yes / 2 No (3 DK, 4 refused), `educ` 1–3, `emp_in` 1 in / 2 out of the workforce, `female` 1 = female.
>   - Missing, don't-know and refused answers become an `Unknown` level.
>   - Income is **categorical**: Lesotho has no `inc_q` at all, so a numeric column would have dropped the whole economy.
> - `train_global.py` (`make train-global`, or `python -m greenlend.train_a --model global`) uses the same pipeline builder with the survey weight `wgt`. CV, the winner choice and all metrics are weighted.
>   - Writes `artifacts/model_a_global.joblib` and **`artifacts/metrics_global.json`**: a separate file, so Model A Africa's `metrics.json` and `make verify` stay unchanged.
>   - Writes `manifest.models.global`.
> - Results (hold-out 28,818, weighted):
>   - **LightGBM** PR-AUC 0.945 (base 0.707) · ROC-AUC **0.877**; LogReg ROC-AUC 0.866.
>   - By region, ROC-AUC ranges from 0.81 to 0.89.
>   - Kenya ROC-AUC 0.80 (n 201, base 88%) · Tanzania 0.75 · Uganda 0.80. Rwanda is not in Findex 2025.
>   - recall@10% is uninformative here: with a 71% base rate its maximum is 0.14.
> - **Kenya driver comparison** → `docs/kenya_driver_comparison.png`:
>   - Zindi 2016–18 (account rate 25%): phone 27% · education 20% · household role 17% · work 15% · age 14% · rural/urban 6%.
>   - Findex 2024 (account rate 90%): work 28% · education 24% · phone 18% · income 16% · age 11% · rural/urban 3%.
>   - Story: "Phones were the gateway; now that 90% of Kenyans are included, work, education and income decide who is still left out."
> - Tests: `tests/test_etl_findex.py`, `tests/test_train_global.py`. The SHAP of the global model adds up to its log-odds.
>
> **Item 5, merged in PR #16 and live on Render:**
> - `train_global.py` now records a **bar per economy**: weighted median out-of-fold score of account holders (same operating point as Model A Africa). Kenya 0.876 · Tanzania 0.459 · Uganda 0.657 · overall 0.798. The model and every metric are unchanged (retrained, identical joblib).
> - `metrics_global.json` adds `bankable_bar_by_economy`, `economies` (ISO3 → name), `bar_policy`, `bankable_bar_source`.
> - `service.py`: loads A-Global when both files exist, `validate_global_profile()`, `economies_list()`. `explain.py`: Findex phrases, `suggest_product_global()`, `explain_rows_global()`.
> - `api.py`: `GlobalProfileIn` (7 Findex fields, `extra="forbid"`), chosen when `model == "global"`; `GET /economies`. Model A Africa requests and their 422s are byte-for-byte as before.
> - Contract v1.1 (`docs/api_contract.md` §3.1): additive only. Tests in `test_api.py`, `test_service.py`, `test_explain.py`, `test_train_global.py`.

1. `etl_findex.py`:
   - read the microdata
   - keep only the allowed columns (PLAN.md §2.2) plus `wgt`, `female` and `account`
   - map "don't know" and "refused" codes to NaN, using the codebook from Step 0
   - collapse education and work into the harmonised levels
   - write `data/processed/findex_clean.parquet`
2. Reuse `train_a.py` with `--model global`:
   - same pipeline
   - pass `sample_weight=wgt` to `fit` (use `model__sample_weight=` through the Pipeline)
   - `country` becomes `economy` (140 levels; LightGBM handles this fine with one-hot)
3. Report global metrics, metrics per `regionwb`, and **Kenya-only** metrics.
4. **Kenya driver comparison:** mean |SHAP| per harmonised feature for Kenya in both models, as one bar chart for the slides.
5. Add `model: "global"` to `/score` (a second `ProfileIn` variant with the Findex fields).

✅ **Done when:** global metrics are in `metrics.json` and the Kenya comparison chart is in `docs/`.

### Step 14 — Fairness and green matrix in the UI ✅ Done (PRs #10, #11, #14)
- Page 2: add the B 2×2 as a Plotly scatter: x = green_score, y = finance_gap, median lines, quadrant labels, top-right shaded.
  - **Deployed:** one point per country (bubble size `n_firms`); stacked shares per quadrant from `share_*_firms`.
  - **Local / video only:** firm points from `es_firms.parquet`.
  - Headline: **"Y% of Kenyan firms are a priority for green lending"**, plus a per-country selector.
- Show `data_source` under every chart.

✅ **Done when:** the demo script steps 4–5 can be shown from the deployed app.

> **Code ready 2026-11-29** (Refilwe; fixes by Hà on branch `step14-15/green-ui-country-lens`):
> - **Files:** `app/components/green_matrix.py` is the UI; `src/greenlend/green_view.py` shapes the data and is tested in `tests/test_green_view.py`.
> - **Page 2 (Ramsey) only needs:**
> ```python
> from components.green_matrix import render_green_matrix, render_fairness_table
> render_green_matrix()
> with st.expander("Fairness check"):
>     render_fairness_table()
> ```
> - **`render_green_matrix()`:**
>   - country selector (default Kenya) with headline **"17% of Kenya's firms are a priority for green lending (1,024 firms surveyed, 2025)"**; the pooled 23% for 5 countries is the second line;
>   - 2×2 with one dot per country (size = firms), the chosen country outlined, median lines, quadrant labels and the top right shaded;
>   - stacked bar of firm shares per quadrant;
>   - the Green Score caption is read from `green_checks.json → green_items_used` (3 items), so it can't go stale.
> - **`render_fairness_table()`:** fairness at `bankable_bar` from `metrics.json`, with a warning when the recall gap is over 10 pts (gender, location and gender × location today).
> - **Data:** `data_source` is shown under every chart. The components read committed artifacts only, so they work in local mode.

---

## Phase 3 · Nice-to-have

### Step 15 — Country Lens (`countries.py`, `app/app_pages/country_lens.py`)
1. **Findex country xlsx, `Data` sheet:** pick the 2024/25 values for account %, mobile money account %, and gender gap. Check the exact series names in the `Series Table` sheet.
2. **FAS CSV:**
   - filter `SEX == "Total"` and `TYPE_OF_TRANSFORMATION == "Per 100,000 adults"`
   - indicators: branches (commercial banks), ATMs, mobile money agent outlets
   - per country, take the latest non-null year ≤ 2024 and keep the year
3. Join on country. Names differ between sources, so build a small ISO3 lookup and fix the mismatches by hand.
4. Prepare features: median-impute only columns with less than 30% missing, drop the rest, then `StandardScaler`.
5. Cluster: k-means with k from 3 to 5, pick by silhouette. Name each cluster from its centroid (e.g. "Mobile-led, few branches").
6. Page:
   - choropleth (`px.choropleth(locations="iso3", color="cluster_name")`)
   - country detail card
   - ES country quadrant (from `green_matrix_country.parquet`) as a second tab, for the 6 ES countries
   - answer to "where next?": countries in the Priority quadrant **and** a mobile-led cluster

✅ **Done when:** the map renders on the deployed app and each cluster has a one-line description.

> **Code ready 2026-11-29** (Refilwe; Rwanda fix by Hà):
> - **Files:** `src/greenlend/countries.py`, `app/app_pages/country_lens.py` (moved from `app/pages/3_Country_Lens.py` in PR #15 so `st.navigation` shows it), `tests/test_countries.py`. `make countries` runs `make green` first, then writes `artifacts/country_clusters.parquet` and `country_clusters.json`.
> - **Scope:** Sub-Saharan Africa by default (`--all` for every economy). Across all economies, mobile money is missing for 43% of countries, so the 30% rule would drop it and "mobile-led" would disappear.
> - **Features:** account %, mobile money % and gender gap (Findex 2024); branches, ATMs and mobile money agents per 100k (FAS, latest year ≤ 2024). The three FAS counts are log-transformed before scaling. ISO3 comes from the FAS series code, so no name matching is needed.
> - **Clusters:** k = 4 (silhouette 0.30), fitted on 35 countries:
>   - *Mid inclusion, mobile-led, wide gender gap* (17): Kenya, Ghana, Uganda, Tanzania;
>   - *Mid inclusion, many branches* (5): e.g. South Africa;
>   - *Low inclusion, many branches* (6);
>   - *Low inclusion, few branches* (7).
> - **Rwanda:** there is no Findex survey after 2017. Rwanda is placed in the nearest cluster afterwards (`km.predict`, same scaling): `cluster_fit_on = "assigned_from_older_data"`. It is not used to fit the clusters and is never "where next". This fallback applies only to green-matrix countries with a survey from 2017 or later.
> - **Where next = Tanzania:** it is in the Priority quadrant and in a mobile-led cluster.

### Step 16 — B-3 synthetic firm demo (`synth_firms.py`) ❌ Cancelled 2026-11-29

> Real ES microdata replaces the synthetic sample (PLAN.md §2.4). Only do this if the team wants a per-firm scatter on the public app, since real firm points can't be deployed. Otherwise skip it.

1. From the public ES dictionary, write the exact codes and answer options for each B variable into `src/greenlend/es_codebook.py`.
2. Generate about 300 firms by sampling raw answers only, with fixed `random_state` and plausible correlations (e.g. larger firms are more likely to have a credit line).
3. Run the **same** `green.py` (level="firm").
4. Use `is_synthetic=True` and `data_source="synthetic_sample"`. The file is firm-level, so it is **not** in the allow-list: **generate it at service startup** with a fixed seed (no raw data is needed) instead of committing it.
5. UI: `st.warning("Synthetic sample — schema demo only. Not real firms.")` above the chart. **No headline statistic on this view.**

✅ **Done when:** the banner is visible, and the API response carries `data_source: "synthetic_sample"`.

### Step 17 — LLM explanation layer (optional) ✅ Done (PR #18), on in the demo since 2026-11-30

> **Done:** `src/greenlend/llm.py`, called from `service.explain()` (not `explain.py`, so the local per-person list never calls an API).
> - **Claude** through the official `anthropic` SDK (pinned `anthropic==2.14.0`). Model `claude-opus-5-5` at effort `low` (short rewrite), with server-side refusal fallback (`fallbacks: "default"`).
> - **Template first, always.** The LLM only rephrases it. **Hard 3 s wall-clock deadline**, `max_retries=0`. Any error, timeout, refusal or cut-off → the template (`source: "template"`).
> - **Guardrail** (`llm.check`): the rewrite must keep the exact score ("89/100") and product name, stay ≤ 700 characters, and contain no "probability", "chance", "%", "because", "repay" or gender words. Otherwise → the template.
> - **Privacy:** only the template paragraph is sent. No gender, no IDs, no raw profile.
> - Rewrites are cached in memory (512 entries), so a repeated preset or cohort click costs one call.
> - `/health` has a new `llm` block: `enabled`, `model`, `timeout_s`, and counters (`used`, `timeout`, `rejected:*`, …).
> - Config: `LLM_ENABLED` (default off), `LLM_MODEL`, `LLM_TIMEOUT`, and `ANTHROPIC_API_KEY` (or `LLM_API_KEY`) as a Render secret. `render.yaml` lists them, with the key as `sync: false`.
> - Tests: `tests/test_llm.py`, offline with a fake client (success, disabled, timeout, API error, refusal, guardrail, cache, contract unchanged).
> - **Live:** the score card shows "AI-written" or "Template". On Render the key is a secret and `LLM_ENABLED=true`: `/health → llm.enabled true, prebuilt 15` (15 rewrites read by a person, 3 redone; `make llm-cache`).
1. In `explain.py`, after the template text: if `LLM_ENABLED`, send the template plus the SHAP list with an instruction like "Rewrite in two plain sentences for a loan officer. Don't add facts."
2. Hard timeout of 3 s and catch every exception → return the template with `source: "template"`.
3. The UI shows a small "AI-written" or "Template" tag.
4. Keep the API key in Render env vars only.

✅ **Done when:** turning `LLM_ENABLED` off, or using a wrong key, still gives a working demo. (Covered by `tests/test_llm.py`; a wrong key → `error:AuthenticationError` in `/health → llm.stats`, template shown.)

---

## Phase 4 · Ship

### Step 18 — README + MODEL_CARD ✅ Done (README, MODEL_CARD.md, docs/LIMITS.md)
**README:**
- one-paragraph pitch
- demo links (UI and API `/docs`)
- architecture diagram (copy PLAN.md §3.1 Mermaid)
- "Get the data" (already written): sources, expected paths, download dates, `make check-data`
- setup commands (`make pipeline`, `make api`, `make ui`)
- headline metrics
- team

**MODEL_CARD.md** (limits section: reuse [docs/LIMITS.md](docs/LIMITS.md)):
- intended use: decision support only, a human decides
- data: Zindi 2016–18, 4 countries; Findex 2024; ES source
- metrics: PR-AUC, ROC-AUC and recall@10% against the 14.1% base rate (CV + hold-out)
- operating point `bankable_bar` and how it's defined; fairness table at that point
- score semantics: an uncalibrated ranking score, plus the calibration-bin table (or the calibration method, if the Step 5 upgrade was done)
- limits: predicts account ownership, not creditworthiness; time gap; Green Score is a proxy; synthetic data labelling
- the Green Score formula and its sensitivity results

### Step 19 — Pitch assets
- **Voting blurb:** problem → Amina → X% → Y% → demo link (from Steps 6 and 12; real data only).
- **Slides (8–10):**
  1. Problem
  2. Amina
  3. Solution (two axes)
  4. Live demo screenshot
  5. Model results (PR-AUC vs baseline)
  6. Fairness
  7. Green matrix
  8. Country Lens / scale
  9. Limits (the "30-second version" in [docs/LIMITS.md](docs/LIMITS.md))
  10. Team
- **Video (2–3 min):** follow the demo script in the brief. Live product within the first 60 s. Record on the deployed app after warming `/health`.

### Step 20 — Submit (deadline − 3h)
- [ ] Every checkbox in PLAN.md §7 Definition of done is ticked
- [ ] A fresh-device test of both URLs
- [ ] Repo public, README links work
- [ ] Submission form done; confirmation screenshot saved
- [ ] Scope frozen. During voting, only bug fixes, and only if the rules allow
