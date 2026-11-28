# GreenLend Copilot — Step-by-Step Build Guide

The steps follow the order of [PLAN.md](PLAN.md): **Must → Should → Nice**. Finish each step's **✅ Done when** check before moving on. Steps marked 🔀 can run in parallel with the step before them if another person is free.

| Phase | Steps | Goal |
|---|---|---|
| 0 · Setup | 0–1 | Everyone can run the repo |
| 1 · Must-have (A-Africa) | 2–11 | Deployed demo: score a profile + priority list |
| 2 · Should-have | 12–14 | Green 2×2 (country), A-Global, fairness in the UI |
| 3 · Nice-to-have | 15–17 | Country Lens map, synthetic firm demo, LLM |
| 4 · Ship | 18–20 | Docs, pitch, submit |

> ⏱ **Cut-rule checkpoint after Step 11.** If it isn't done by ~70% of build time, skip to Step 18.

---

## Phase 0 · Setup

### Step 0 — Kickoff checks (30 min, whole team)
1. Confirm the **submission deadline, format**, and whether repo updates are allowed during voting.
2. Check whether the official case study provides its own data.
3. Fill in workstream owners in PLAN.md §5. Pick who presents.
4. **Enterprise Surveys:** check the microdata request status. On enterprisesurveys.org, note which **green** indicators are published per country → choose **B-1** or **B-2**.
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
                "Other relative", "Other non-relatives", "Dont know"]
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

✅ **Done when:** 3 slide-ready charts plus 3 written observations.

### Step 5 — Baseline + LightGBM (`src/greenlend/train_a.py`)
```python
pre = ColumnTransformer([
    ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_FEATURES),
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
4. **Threshold:** choose the one that maximises F1 on the CV predictions; save it.
5. **Fairness:** on the hold-out, at that threshold, compute recall, precision and positive rate by `gender_of_respondent`, `location_type`, and gender × location. Flag any recall gap above 10 points.
6. Write `artifacts/metrics.json`:
```json
{"model_version": "africa-2026-11-29-01",
 "logreg": {"pr_auc": 0.0, "roc_auc": 0.0, "recall_at_10": 0.0},
 "lgbm":   {"pr_auc": 0.0, "roc_auc": 0.0, "recall_at_10": 0.0},
 "holdout": {...}, "threshold": 0.0, "base_rate": 0.141,
 "fairness": {"gender": {...}, "location": {...}}}
```

✅ **Done when:** LightGBM beats LogReg on PR-AUC (or you can explain why not), and `metrics.json` exists.

### Step 6 — Out-of-fold scores + priority list (in `train_a.py`)
1. Run `cross_val_predict(lgbm, X_all, y_all, cv=5, method="predict_proba")[:, 1]` over **all of Train**. Every person then gets a score from a model that never saw them.
2. `bankable_bar = median(oof[y == 1])`
3. Priority list: `y == 0` and `oof >= bankable_bar`, sorted by score within each country.
4. **X% = len(priority) / len(y == 0)** → this is the "share of the unbanked who look bankable" statistic. Also compute it per country.
5. Save `artifacts/priority_list.parquet` with `profile_id`, `country`, `gender`, `location`, `score`, and the raw features (needed for explanations).

✅ **Done when:** X% is computed overall and per country, and it looks plausible (not 0% and not 90%).

### Step 7 — SHAP + template explanations (`src/greenlend/explain.py`)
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
6. Product rules (simple, ordered, first match wins):
   - phone + no account → **mobile-money wallet / savings**
   - self-employed or farming → **micro-loan / agri input loan**
   - formally employed → **basic bank account + salary account**
   - otherwise → **group savings (chama) onboarding**
7. Save the explainer with joblib, or rebuild it at API startup (it's cheap for trees).

✅ **Done when:** `explain(profile)` returns `{positives, negatives, text, suggested_product}` for 5 hand-picked profiles, and the sentences read naturally.

### Step 8 — Artifacts + manifest
Save to `artifacts/`:
- `model_a_africa.joblib`: the whole `Pipeline`
- `metrics.json`
- `priority_list.parquet`
- `manifest.json`:
```json
{"model_version": "africa-2026-11-29-01", "trained_at": "...",
 "data": {"Financial_Inclusion_in_Africa_Train.csv": "<sha256>"},
 "threshold": 0.0, "bankable_bar": 0.0, "artifacts": ["model_a_africa.joblib", "..."]}
```
Commit `artifacts/`. Check that the total size is under ~50 MB.

✅ **Done when:** `make pipeline` from a clean checkout recreates every artifact.

### Step 9 — FastAPI (`src/greenlend/api.py`)
1. Pydantic `ProfileIn`: one `Literal[...]` field per category list from `schemas.py`, plus `age_of_respondent: int = Field(ge=16, le=100)`, `household_size: int = Field(ge=1, le=30)`, and `model: Literal["africa", "global"] = "africa"`. Gender is not a field.
2. Load the model, manifest and priority list **once** at startup (lifespan handler).
3. Endpoints, as in PLAN.md §5:
   - `GET /health` → `{status, model_versions, artifact_hash}`
   - `POST /score` → `{probability, segment, model_version, data_source}`
     - segment: `"underserved_likely"` if p ≥ bankable_bar, `"low"` otherwise
     - `"banked_like"` only applies to the priority list, where account status is known
   - `POST /explain` → the score fields plus the explanation from Step 7, with `source: "template"`
   - `GET /priority?country=&gender=&location=&limit=50`
   - `POST /decisions` → append to SQLite `artifacts/decisions.sqlite` (gitignored)
4. Add CORS middleware (allow all origins; fine for the demo).

`tests/test_api.py` with `fastapi.testclient.TestClient`:
- `/health` returns 200
- a valid profile returns 200 and 0 ≤ p ≤ 1
- `job_type: "Astronaut"` returns 422
- a request that includes gender is ignored or rejected (pick one behaviour and test it)
- `/priority?country=Kenya` returns only Kenya rows

✅ **Done when:** `make api` works, `/docs` shows every endpoint, and `make test` passes.

### Step 10 — Streamlit UI, pages 1–2 (`app/`) 🔀 (can start against a mocked API after Step 9.1)
- `app/Home.py`: title, one-line pitch, Amina persona card, links to the pages, and a footer with `model_version` from `/health`.
- `app/api_client.py`: read `API_URL` from `st.secrets` or the environment; wrap calls with a 30 s timeout. On failure, show `st.error("API offline — try again in 30s")`. Never fail silently.
- `pages/1_Score_a_Profile.py`:
  - form with select boxes from `schemas.py` → POST `/explain`
  - result: probability gauge or metric, segment badge, positive and negative reasons as two columns, suggested product
  - **Accept / Edit / Reject** buttons. Edit opens a `st.text_area` prefilled with the text. Each button POSTs `/decisions` and also appends to `st.session_state.decisions`, offered via `st.download_button` as CSV.
- `pages/2_Priority_Portfolio.py`:
  - filters for country, gender, location → GET `/priority`
  - headline metric: **"X% of the unbanked in this sample look bankable"**
  - ranked table; clicking a row shows its explanation
  - expander with the fairness table from `metrics.json`

✅ **Done when:** the full demo story (score → Accept → priority list) works locally against the local API.

### Step 11 — Deploy ⛳ (must-have checkpoint)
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

**Verify:** open the UI on a phone over mobile data (not office Wi-Fi), score a profile and click Accept.

✅ **Done when:** both public URLs are in the README and the phone test passes. **The must-have is done.**

---

## Phase 2 · Should-have

### Step 12 — Component B, country level (B-2) (`src/greenlend/etl_es.py`, `green.py`)
1. Download the published ES country indicators. Save the CSV to `dataset/es_country_indicators.csv` and **write the URL and download date in the README**.
2. Build one row per country with the raw % for:
   - access to finance as a major constraint
   - % with a bank loan or line of credit
   - every green indicator that is published
3. `green.py`: implement the formulas from PLAN.md §2.5 **once**, taking a DataFrame with a `level` argument ("firm" or "country"):
   - each component scaled to 0–1
   - rescale the weights when items are missing, with a minimum item count
   - weighted median split → `quadrant`
4. Checks, saved to `artifacts/green_checks.json`:
   - PC1 loadings vs the weights
   - ±20% weight sensitivity: % of rows that change quadrant
   - Y% with equal weights
5. **Y% = share of countries (or firms, under B-1) in "Priority for green lending"**.
6. Save `artifacts/green_matrix_country.parquet` with `data_source = "es_aggregates"`.
7. API: `GET /firms/matrix?level=country`.

✅ **Done when:** Y% and the sensitivity results exist, and every row has `data_source`.

### Step 13 — A-Global on Findex 2025 🔀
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

### Step 14 — Fairness and green matrix in the UI
- Page 2: add the B-2 2×2 as a Plotly scatter: x = green_score, y = finance_gap, median lines, quadrant labels, top-right shaded. Headline: **"Y% of countries …"**.
- Show `data_source` under every chart.

✅ **Done when:** the demo script steps 4–5 can be shown from the deployed app.

---

## Phase 3 · Nice-to-have

### Step 15 — Country Lens (`countries.py`, `pages/3_Country_Lens.py`)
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
   - B-2 quadrant as a second tab
   - answer to "where next?": countries in the Priority quadrant **and** a mobile-led cluster

✅ **Done when:** the map renders on the deployed app and each cluster has a one-line description.

### Step 16 — B-3 synthetic firm demo (`synth_firms.py`)
1. From the public ES dictionary, write the exact codes and answer options for each B variable into `src/greenlend/es_codebook.py`.
2. Generate about 300 firms by sampling raw answers only, with fixed `random_state` and plausible correlations (e.g. larger firms are more likely to have a credit line).
3. Run the **same** `green.py` (level="firm").
4. Save `artifacts/firms_SYNTHETIC_sample.parquet` with `is_synthetic=True` and `data_source="synthetic_sample"`.
5. UI: `st.warning("Synthetic sample — schema demo only. Not real firms.")` above the chart. **No headline statistic on this view.**

✅ **Done when:** the banner is visible, and the API response carries `data_source: "synthetic_sample"`.

### Step 17 — LLM explanation layer (optional)
1. In `explain.py`, after the template text: if `LLM_ENABLED`, send the template plus the SHAP list with an instruction like "Rewrite in two plain sentences for a loan officer. Don't add facts."
2. Hard timeout of 3 s and catch every exception → return the template with `source: "template"`.
3. The UI shows a small "AI-written" or "Template" tag.
4. Keep the API key in Render env vars only.

✅ **Done when:** turning `LLM_ENABLED` off, or using a wrong key, still gives a working demo.

---

## Phase 4 · Ship

### Step 18 — README + MODEL_CARD
**README:**
- one-paragraph pitch
- demo links (UI and API `/docs`)
- architecture diagram (copy PLAN.md §3.1 Mermaid)
- dataset download links and dates
- setup commands (`make pipeline`, `make api`, `make ui`)
- headline metrics
- team

**MODEL_CARD.md:**
- intended use: decision support only, a human decides
- data: Zindi 2016–18, 4 countries; Findex 2024; ES source
- metrics: PR-AUC, ROC-AUC and recall@10% against the 14.1% base rate (CV + hold-out)
- fairness table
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
  9. Limits
  10. Team
- **Video (2–3 min):** follow the demo script in the brief. Live product within the first 60 s. Record on the deployed app after warming `/health`.

### Step 20 — Submit (deadline − 3h)
- [ ] Every checkbox in PLAN.md §7 Definition of done is ticked
- [ ] A fresh-device test of both URLs
- [ ] Repo public, README links work
- [ ] Submission form done; confirmation screenshot saved
- [ ] Scope frozen. During voting, only bug fixes, and only if the rules allow
