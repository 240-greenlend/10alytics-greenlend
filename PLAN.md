# GreenLend Copilot — Build Plan

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Matched Team 240
Kickoff 29 Nov · Submission deadline **TBC at kickoff (possibly 30 Nov)** · Voting 30 Nov–4 Dec · Top 10 on 5 Dec · Final 6 Dec

> **Goal:** a public, working demo where a loan officer (Amina, Nairobi) scores a person, sees why, and gets a ranked list of people to approach. A country view then shows where green lending should launch first. Ship component A (Africa) end to end first. Everything else is extra.

---

## 1. Scope

| Priority | Item | Done when |
|---|---|---|
| **Must** | **A-Africa**: Inclusion model on Zindi → API → UI, deployed | Public URL works from a phone |
| **Should** | Fairness check (gender, rural/urban) at `bankable_bar` | Table in `metrics.json` + MODEL_CARD |
| **Should** | **B**: Finance Gap × Green 2×2, at country level if firm microdata is late | `/firms/matrix` returns quadrants; chart in UI |
| **Should** | **A-Global**: same idea on Findex 2025 microdata (140 economies) | Global metrics + Kenya cross-check |
| **Nice** | **Country Lens**: k-means on Findex + IMF FAS, choropleth, B quadrant overlay | Map page live |
| **Nice** | B firm-level demo on labelled synthetic sample (see §2.4) | 2×2 of sample firms with "SYNTHETIC" watermark |
| **Nice** | LLM explanations | Behind a flag; template text is the default |

**Cut rule:** if A-Africa is not deployed by **~70% of build time** (about hour 25 if the deadline is 30 Nov at 23:59), stop everything below "Should: fairness" and polish A, the video and the slides.

### Framing decisions (agreed up front)
1. **Two lists for one officer:** people (inclusion, A) and firms or countries (green lending, B). No dataset links individuals to green practices, so we never claim we rank *people* by greenness.
2. **"Likely to adopt", not "creditworthy":** A predicts account ownership, not repayment. Use the wording "underserved but likely to adopt formal finance".
3. **Gender is not a model feature.** It is used only in the fairness audit. Enforced twice: the API rejects it (422) and the service strips it.
4. **Every number in the pitch comes from real data.** Synthetic firm data is only for showing the interface.

---

## 2. Data

All raw files live in `dataset/` and stay local. **No raw or row-level data is committed and Git LFS is not used.** The README section "Get the data" lists sources, expected paths and download dates, and `scripts/check_data.py` verifies each file's sha256 against `artifacts/manifest.json`.

| Dataset | File(s) | Purpose | Facts checked |
|---|---|---|---|
| **Financial Inclusion in Africa** (Zindi) | `Financial_Inclusion_in_Africa_{Train,Test,VariableDefinitions}.csv` | **A-Africa**: find people likely to use formal finance; flag "potential users" without an account | Train: 23,524 rows. Rwanda 2016: 8,735 · Tanzania 2017: 6,620 · Kenya 2018: 6,068 · Uganda 2018: 2,101. `bank_account` = Yes 3,312 (**14.1%**). **Test has no labels** (10,086 rows). |
| **Global Findex 2025 microdata** | `findex_microdata_2025_labelled_update112425.csv` (50 MB) | **A-Global**: scale A worldwide | 144,090 rows, 140 economies. `account` = 1 for 74%. Includes Kenya, Tanzania, Uganda, Ghana, Nigeria. **Rwanda is not included.** Survey weight `wgt`. |
| **Global Findex 2025 country level** | `Findex_Country_Level.xlsx` (sheets: Notes, Data, Series Table, Updates) | **Country Lens**: inclusion, mobile money, gender gap | — |
| **IMF Financial Access Survey** | `Financial_Access_Survey.csv` (long format, 32,482 rows, 195 countries, 2004–2025) | **Country Lens**: how much financial infrastructure exists | Already has normalised figures: `TYPE_OF_TRANSFORMATION` = "Per 100,000 adults" / "Per 1,000 adults" / "Per 1,000 square km" |
| **WB Enterprise Surveys** | ⬜ microdata access pending | **B**: Finance Gap Score + Green Score → 2×2 | Fallback in §2.4 |
| Findex 2025 report | `../9781464822049.pdf` | Source for the unbanked headline figure | — |

### 2.1 A-Africa (Zindi) — the primary model
- **Features:** `country`, `location_type`, `cellphone_access`, `household_size`, `age_of_respondent`, `relationship_with_head`, `marital_status`, `education_level`, `job_type`.
- **Audit only:** `gender_of_respondent`. **Dropped:** `uniqueid`. `year` duplicates `country`, so drop it or keep it, but don't count it as a signal.
- **Evaluation:** only Train has labels. Use stratified 5-fold CV on Train (stratify on `bank_account` × `country`) plus a held-out 20% for the final report. Test can only be used as an unlabelled scoring pool or a Zindi leaderboard submission.
- **Priority list:** score with **out-of-fold** predictions. In-sample scores would overfit. Keep `bank_account = No` and OOF score ≥ **the median OOF score of people who do have an account** ("looks at least as bankable as a typical account holder"), ranked per country. Don't use "top decile of the unbanked": that makes X% = 10% by construction.
- **Priority cohorts (what gets deployed):** group the unbanked by `country × location_type × cellphone_access × job_type` (alternative: `education_level`). Each cohort gets `n_unbanked`, `share_look_bankable` (0–1), `avg_score`, `suggested_product`, `representative_profile` and `data_source`. Cohorts with fewer than 20 people are suppressed. The per-person list stays local (decision in §9 Q6).

### 2.2 A-Global (Findex) — harmonised features
Findex doesn't have every Zindi column, so A-Global is a separate model trained on shared concepts:

| Concept | Zindi | Findex 2025 |
|---|---|---|
| Rural/urban | `location_type` | `urbanicity` |
| Phone | `cellphone_access` | `con*` phone-ownership item (**check codebook**) |
| Age | `age_of_respondent` | `age` |
| Education (3 levels) | `education_level` (collapse) | `educ` |
| Work | `job_type` (collapse) | `emp_in` |
| Income | — | `inc_q` |
| Gender (audit only) | `gender_of_respondent` | `female` |

- **Excluded from Findex (they follow from having an account):** `account_fin`, `account_mob`, `dig_account`, `borrowed`, `saved`, `receive_*`, `merchantpay_dig`, `pay_utilities`, `domestic_remittances`, `anydigpayment`, all `fin*`, `fh*`. Map "don't know" and "refused" codes to missing.
- **Kenya cross-check:** compare which features drive the score in the two models for Kenya. Zindi is 2016–2018 and Findex is 2024, so the base rates differ a lot. Present this as "inclusion has moved; the drivers are stable (or not)". It also makes a good slide.

### 2.3 Country Lens (Findex country level + IMF FAS)
- **Findex indicators:** account ownership %, mobile money account %, gender gap (male − female account %), and digital payments %. Use 2024/25 values.
- **FAS indicators:** commercial bank branches per 100k adults, ATMs per 100k adults, and mobile money agent outlets (registered/active) per 100k adults. Filter `SEX = Total`, take the latest non-null year ≤ 2024, and record that year.
- **Method:** join on ISO3 → impute or drop sparse columns → standardise → k-means (k = 3–5, chosen by silhouette) → Plotly choropleth. Name each cluster by its profile (e.g. "mobile-led, low branches").

### 2.4 Component B — Enterprise Surveys, with two fallbacks

**Plan B-1: firm microdata (if approved in time).**
- Finance Gap Score candidate variables:
  - access to finance as an obstacle
  - has a line of credit or loan
  - applied for a loan / was rejected
  - % of working capital financed internally
- Green Score candidates come from the Green Economy module. Examples from the 2024 Philippines dictionary:
  - `ge8b`: climate-related measures in the past 3 years
  - `ge7b`: type of CO2 emissions target
  - energy-management items
  - electricity use relative to sales
- **Verify every variable code and its response options in the Microdata Library dictionary** before coding. Codes and wording differ between survey rounds.
- **Method:** normalise to 0–1 → published weights → PCA check (does PC1 agree with the weights?) → ±20% weight sensitivity → median split → 2×2.

**Plan B-2: country-level 2×2 (default if microdata is late). This is real data.**
- Use the aggregated indicators published on enterprisesurveys.org. The finance side includes "% firms identifying access to finance as a major constraint" and "% firms with a bank loan/line of credit".
- **To check at kickoff:** whether published *green* aggregates exist, and for which countries. If there are too few, use a reduced Green Score built from what is published, and say so.
- Plot **countries** on Finance Gap × Green. Message: *"Countries with many credit-constrained firms that already show green practices are where to launch green lending first."*
- Show it inside **Country Lens** as an overlay or second tab. The voting statistic **Y%** comes from here.

**Plan B-3: firm-level demo on a labelled synthetic sample (UI only).**
- Generate about 300 firms that **follow the real ES schema exactly**: the same variable names (`ge8b`, `ge7b`, the finance items) and the same response codes, taken from the public dictionary.
- Labelling rules: the file name is `firms_SYNTHETIC_sample.parquet`, each row has `is_synthetic = True`, the API returns `"data_source": "synthetic_sample"`, and the UI shows a visible **"Synthetic sample — schema demo only"** banner.
- **Never** use it for statistics, slides or the voting blurb. Its only job is to prove that the pipeline will run unchanged when real microdata arrives.

### 2.5 Recommended structure for component B

The same structure serves B-1 (real firms), B-2 (countries) and B-3 (synthetic firms), so `green.py` is written once.

> ⚠️ Variable codes marked **(verify)** are candidates. Confirm each code, question wording and answer options in the Microdata Library dictionary for the survey round you use. ES codes drift between rounds. Only `ge7b` and `ge8b` were read from the 2024 Philippines dictionary.

#### Firm table (`firms` — one row per firm)

| Group | Columns | Notes |
|---|---|---|
| ID | `idstd` (verify), `country`, `iso3`, `survey_year`, `sector`, `size_class` | Sector and size are needed for fair comparisons |
| Weight | `wstrict` (verify) | ES sampling weight; use it for every % we report |
| Finance raw | access-to-finance obstacle (`k30`, 0–4), line of credit/loan (`k8`), applied for loan + outcome, % working capital from internal funds (`k3a`) — all (verify) | Keep the raw codes; never overwrite them |
| Green raw | `ge8b` climate measures, `ge7b` CO2 target type, CO2 monitoring item, energy-management items, electricity cost, total sales — all (verify) | Same |
| Derived | `fg_obstacle`, `fg_no_credit`, `fg_rejected`, `fg_self_fin`, **`finance_gap`** · `gs_climate`, `gs_target`, `gs_monitor`, `gs_energy`, `gs_elec`, **`green_score`** · `n_fg_items`, `n_gs_items`, **`quadrant`** | Each component scored 0–1, where 1 means more constrained or greener |
| Provenance | `data_source` (`es_microdata` \| `es_aggregates` \| `synthetic_sample`), `is_synthetic` | Required on every row |

#### Finance Gap Score (0–1; higher = more constrained)

| Component | Rule | Weight |
|---|---|---|
| `fg_obstacle` | Obstacle severity 0–4 → ÷ 4 | 0.35 |
| `fg_no_credit` | No line of credit or loan → 1, else 0 | 0.25 |
| `fg_rejected` | Applied and rejected, **or** didn't apply for reasons other than "no need" (discouraged borrower) → 1 | 0.25 |
| `fg_self_fin` | % working capital from internal funds ÷ 100 | 0.15 |

#### Green Score (0–1; higher = greener practice)

| Component | Rule | Weight |
|---|---|---|
| `gs_climate` | `ge8b`: any climate-related measure in the past 3 years → 1 | 0.30 |
| `gs_target` | `ge7b`: no target 0 · weaker target type 0.5 · strongest type 1 (set the ordering once the options are confirmed) | 0.20 |
| `gs_monitor` | Monitors CO2 emissions → 1 | 0.20 |
| `gs_energy` | Number of energy-management measures ÷ maximum possible | 0.20 |
| `gs_elec` | Electricity cost ÷ sales, **percentile within country × sector, inverted** (heavy industry isn't penalised just for its sector) | 0.10 |

#### Rules
- **Missing items:** rescale weights over the components a firm has. If fewer than 3 of 4 (finance) or 3 of 5 (green) are present, the score is NA and the firm is left off the matrix. Report how many firms were dropped.
- **Quadrant:** split each axis at its survey-weighted median. Use the brief's labels: *Priority for green lending* (high gap, high green), *Support with conditions*, *Sustainable partners*, *Monitor environmental risk*.
- **Checks (shown in the model card):**
  1. PC1 of the green components should load in the same direction as the weights.
  2. Change each weight by ±20%; the share of firms that switch quadrant should be under 10%.
  3. Also report Y% with equal weights.
- **B-2 (country level):** same columns with one row per country. Each component is the published % of firms (e.g. `fg_no_credit` = 100 − % with a credit line, ÷ 100). Use the published green aggregates that exist, and apply the same weights and median split across countries.
- **B-3 (synthetic):** `synth_firms.py` draws raw answers using the real codes, for example the 0–4 obstacle scale and Yes/No/Don't-know codes. It then runs the **same** `green.py`, so the derived columns are computed, never invented.

---

## 3. Architecture

**Design idea: train offline, serve online. The `artifacts/` folder is the contract between them.** Heavy work (ETL, training, SHAP, clustering, the Green matrix) runs once on a laptop and writes versioned files. The deployed API only loads those files and answers requests, so it starts fast, never retrains, and every screen shows the same numbers.

### 3.1 Overview

```mermaid
flowchart TB
  subgraph SRC["① Sources · dataset/ (gitignored)"]
    Z[Zindi Africa<br/>Train/Test CSV]
    FM[Findex 2025<br/>microdata]
    FC[Findex 2025<br/>country xlsx]
    FAS[IMF FAS CSV]
    ES[Enterprise Surveys<br/>microdata · aggregates · synthetic]
  end

  subgraph ETL["② ETL + validation · src/greenlend/etl_*.py"]
    V[Pandera schemas<br/>clean · encode · harmonise]
    P[(data/processed/*.parquet)]
  end

  subgraph OFF["③ Offline jobs · make pipeline"]
    A1[train_a --africa<br/>LogReg → LightGBM · CV · fairness]
    A2[train_a --global<br/>Findex, weighted]
    G[green.py<br/>Finance Gap · Green Score · quadrants]
    C[countries.py<br/>k-means on Findex + FAS]
  end

  subgraph ART["④ artifacts/ · allow-listed files committed"]
    M[model_a_*.joblib<br/>sklearn Pipeline · explainer rebuilt at startup]
    J[metrics.json · manifest.json]
    L[priority_cohorts · country_clusters · green_matrix_country .parquet<br/>aggregates only · per-person list stays local]
  end

  subgraph API["⑤ FastAPI · Render"]
    S[/score · /explain/]
    R[/cohorts · /presets · /firms/matrix · /countries/]
    D[/decisions · /health/]
    X[Explainer<br/>template ✓ · LLM optional]
  end

  subgraph UI["⑥ Streamlit · Streamlit Cloud"]
    U1[Score a Profile]
    U2[Priority Portfolio]
    U3[Country Lens]
  end

  Z & FM & FC & FAS & ES --> V --> P
  P --> A1 & A2 & G & C
  A1 & A2 --> M & J & L
  G & C --> L
  M --> S
  L --> R
  S --> X
  U1 -- HTTP --> S
  U1 -- Accept/Edit/Reject --> D
  U2 -- HTTP --> R
  U3 -- HTTP --> R
  SV[[greenlend.service<br/>in-process fallback]]
  M --> SV
  L --> SV
  UI -. API asleep or slow .-> SV
```

### 3.2 Layers and responsibilities

| Layer | Runs where | Does | Doesn't |
|---|---|---|---|
| ① Sources | `dataset/` locally | Raw files, untouched | Get committed |
| ② ETL | Laptop | Load, Pandera-validate, clean missing codes, harmonise Zindi↔Findex, write parquet | Contain modelling logic |
| ③ Offline jobs | Laptop / `make pipeline` | Train, evaluate, explain, score everyone (out-of-fold), cluster, compute B | Run on the server |
| ④ Artifacts | Git repo (explicit allow-list) | `model_a_*.joblib`, `metrics.json`, `manifest.json` (data hashes + model versions), aggregate tables: priority cohorts (n ≥ 20), country clusters, country green matrix | Hold raw or row-level data |
| ⑤ API | Render (free tier) | Thin wrapper over `greenlend.service`: validate input, call the service, log decisions | Train, read `dataset/`, or hold its own scoring logic |
| ⑥ UI | Streamlit Cloud | Forms, filters, charts, Accept/Edit/Reject; calls the API first, then falls back to `greenlend.service` in-process | Duplicate scoring logic (it imports the same service) |

### 3.3 Key design rules
1. **One preprocessing object.** Encoding lives inside a saved sklearn `Pipeline(ColumnTransformer → model)`. Training and the API use the same object, so the encoding at serving time always matches training.
2. **Schemas from one source.** Category lists in `schemas.py` feed both Pandera (data) and Pydantic (API `Literal[...]` fields). An unknown category in a request returns 422 instead of a silent wrong score.
3. **Online vs precomputed.** Only `/score` and `/explain` compute per request (milliseconds with LightGBM + TreeExplainer). Priority cohorts, the Green matrix and clusters are precomputed aggregate parquet files filtered in memory. Clicking a cohort scores its `representative_profile` live through `/explain`.
4. **Provenance everywhere.** `manifest.json` records model version, training date, data files + hashes and metrics. Every API response carries `model_version` and `data_source`, and the UI shows them in a footer or banner. This is what keeps synthetic data labelled.
5. **Explanation fallback chain.** `/explain` always builds the template text first. If `LLM_ENABLED` is set and the call returns within ~3 s, it rewrites that text; otherwise the template is returned with `source:"template"`. The demo never depends on the LLM.
6. **Human in the loop.** `POST /decisions {profile_id, decision, edited_text, officer}` appends to SQLite. Render's disk is temporary, so also offer a CSV download in the UI. That's enough for a demo, and the pitch can describe a proper store as the scale path.
7. **Two models, one interface.** `/score` takes `model: "africa" | "global"`; each loads its own pipeline and explainer behind the shared `GreenLendService`.
8. **One service, two doors.** All scoring, explanation and list logic lives in `greenlend.service`. FastAPI is a thin wrapper around it. Streamlit calls the API with a short timeout (3 s connect / 8 s read). If that fails, it imports the service and runs the same code and artifacts in-process for the rest of the session. The footer shows "Served by API" or "Local mode". A Render cold start can never freeze the demo.
9. **One operating point, set per country.** `bankable_bar` = the median out-of-fold score of account holders **in the person's country** (decided 2026-11-28 after the fairness audit; `--bar-policy global` keeps one overall bar). The same bars drive the segment, the priority list, X% and the fairness table. X% is also reported at the 25th/75th percentile for sensitivity. The F1-optimal threshold is reported for reference only.
10. **Inclusion score, not probability.** Class reweighting pushes scores upward, so the output is called `inclusion_score`. It is shown as 0–100, with the caption "for ranking, not a probability". Calibrating (no reweighting + `CalibratedClassifierCV`) is an optional upgrade; only after it may the UI say "estimated probability".

### 3.4 Request flow — "Score a Profile"

```mermaid
sequenceDiagram
  actor Amina
  participant UI as Streamlit
  participant API as FastAPI
  participant M as Pipeline + SHAP
  participant LLM as LLM (optional)
  Amina->>UI: enter profile
  UI->>API: POST /explain {model:"africa", ...}
  API->>API: Pydantic validate (422 on bad input)
  API->>M: predict_proba + SHAP values
  M-->>API: inclusion_score = 0.71, top ± features
  API->>API: template text + product rule
  opt LLM_ENABLED and replies < 3 s
    API->>LLM: rewrite template
    LLM-->>API: plain-language text
  end
  API-->>UI: {inclusion_score, segment, reasons, product, source, model_version}
  UI-->>Amina: score card + Accept / Edit / Reject
  Amina->>UI: Accept
  UI->>API: POST /decisions
```

### 3.5 Deployment and config

| Piece | Host | Config |
|---|---|---|
| API | Render web service (`uvicorn greenlend.api:app`) | `render.yaml`; env `LLM_ENABLED`, `LLM_API_KEY` (secret), `ARTIFACT_DIR` |
| UI | Streamlit Cloud (`app/Home.py`) | Secret `API_URL` |
| Artifacts | Allow-listed files shipped in the repo: `*.joblib`, `*.json`, `green_matrix_country.parquet` | Keep the total under ~50 MB; no LFS |

**Demo safety:**
- Render's free tier sleeps when idle, so call `/health` 2 minutes before presenting.
- The UI also sends a background `/health` on start to wake Render. It never waits for it.
- If the API doesn't answer within the short timeout, the UI switches to **local mode** (in-process `greenlend.service`, same artifacts), with a visible footer tag and a "Retry API" button. In local mode, decisions are kept in the session and the CSV download.
- Streamlit Cloud needs `packages.txt` with `libgomp1` so LightGBM can run in local mode.
- Last resort: the pre-recorded video.

### 3.6 Scale path (for the pitch)
The same API can be embedded in a lending app. Add auth, a Postgres decision store and scheduled retraining when new Findex/ES rounds arrive, and A-Global already covers 140 economies.

---

## 4. Repo layout

```
10alytics-greenlend/
├── PLAN.md  README.md  MODEL_CARD.md  requirements.txt  render.yaml  .gitignore
├── dataset/          raw inputs (gitignored; README "Get the data" + scripts/check_data.py)
├── data/processed/   zindi_clean.parquet  findex_clean.parquet  country_features.parquet
├── notebooks/        01_eda_zindi  02_model_a_africa  03_model_a_global  04_country_lens  05_green
├── src/greenlend/
│   ├── etl_zindi.py  etl_findex.py  etl_fas.py  etl_es.py
│   ├── schemas.py        Pandera (data) + Pydantic (API)
│   ├── train_a.py        LogReg + LightGBM, CV, metrics, fairness, OOF scores → priority cohorts
│   ├── data_policy.py    check_table(): no person-level columns, data_source, cohorts ≥ 20
│   ├── presets.py        hand-made "Amina's customers" sample profiles
│   ├── explain.py        SHAP → template sentences (+ optional LLM)
│   ├── green.py          Finance Gap, Green Score, PCA, sensitivity, quadrants (firm or country)
│   ├── synth_firms.py    schema-faithful synthetic sample generator (labelled)
│   ├── countries.py      k-means + cluster naming
│   ├── service.py        GreenLendService: score, explain, cohorts, presets (used by API and UI fallback)
│   └── api.py            thin FastAPI wrapper over service.py
├── app/              Home.py + pages/1_Score_a_Profile.py, 2_Priority_Portfolio.py, 3_Country_Lens.py
├── artifacts/        committed: model_a_africa.joblib  model_a_global.joblib  manifest.json  metrics.json
│                                priority_cohorts.parquet  country_clusters.parquet  green_matrix_country.parquet
│                     local only: priority_list.parquet  decisions.sqlite
├── scripts/          check_data.py (sha256 vs manifest)
├── tests/            test_schemas.py  test_etl.py  test_check_data.py  test_data_policy.py  test_api.py
└── docs/             architecture.png
```

**Data policy:** `dataset/` and `data/processed/` are gitignored. `artifacts/` uses an explicit allow-list in `.gitignore`: `model_a_*.joblib`, `*.json`, `green_matrix_country.parquet`, `country_clusters.parquet`, `priority_cohorts.parquet`. Every committed table has a `data_source` column. `tests/test_data_policy.py` reads every git-tracked parquet and fails on person-level columns or cohorts under 20 people. The per-person `priority_list.parquet` (score, explanation and product, no raw features) stays local. No Git LFS.

---

## 5. Workstreams and tasks

Fill in owners at kickoff.

| # | Workstream | Owner | Tasks | Output |
|---|---|---|---|---|
| 1 | **ETL** | | Zindi, Findex and FAS loaders + Pandera schemas → parquet; Zindi↔Findex harmonisation map | Parquet + `test_etl.py` |
| 2 | **A-Africa** | | LogReg baseline → LightGBM (class weights) → CV PR-AUC, ROC-AUC, recall@top-10% → fairness by gender × location → SHAP → OOF scores → priority cohorts (n ≥ 20) + local per-person list | Artifacts, **X%** statistic |
| 3 | **A-Global** | | Same pipeline on Findex harmonised features with `wgt`; global + by-region + Kenya metrics; Kenya driver comparison | `model_a_global`, comparison chart |
| 4 | **Explanations** | | Top-3 positive / top-3 negative SHAP → phrase map → sentence + product rule, job before phone (formal job → salary account; farming/self-employed → agri input loan / micro-loan, via mobile money if phone; phone → mobile-money wallet; else group savings) | `explain()` |
| 5 | **B (Green)** | | Kickoff: check ES microdata and published green aggregates → B-2 country 2×2 → (B-1 if data arrives) → B-3 synthetic generator from the dictionary | `green_matrix_country.parquet`, **Y%** statistic |
| 6 | **Country Lens** | | Findex country + FAS features → k-means → choropleth + B-2 overlay | `country_clusters.parquet` |
| 7 | **API** | | `service.py` holds the logic; FastAPI + Pydantic wrap it (endpoints below); every response includes `model_version` + `data_source`; UI falls back to the service in-process | `service.py`, `api.py` + tests |
| 8 | **UI** | | 3 Streamlit pages; Accept / Edit / Reject log; filters: country, gender, urban/rural; synthetic banner | `app/` |
| 9 | **Deploy and QA** | | API on Render, UI on Streamlit Cloud; phone test; warm `/health` before the demo | Public URLs |
| 10 | **Story** | | README, MODEL_CARD, 8–10 slides, 2–3 min video, voting blurb (X%, Y%, both from real data) | Submission pack |

### API contract (draft)
```
POST /score    {model:"africa"|"global", country, age, education, job, location, has_phone, household_size?, ...}
           →   {inclusion_score (0–1, ranking), score_type:"ranking_score", segment:"underserved_likely"|"banked_like"|"low", model_version, data_source}
POST /explain  same body → {positives, negatives, text, suggested_product, source:"template"|"llm"}
GET  /firms/matrix?level=country|firm
           →   [{id, name, finance_gap, green_score, quadrant, data_source:"es_aggregates"|"es_microdata"|"synthetic_sample"}]
GET  /countries → [{iso3, cluster, cluster_name, account_pct, mobile_money_pct, gender_gap, branches_100k, agents_100k, fas_year}]
GET  /cohorts?country=&location=&phone=&job=&limit=50
           →   [{cohort_id, country, location_type, cellphone_access, job_type, n_unbanked (≥ 20), share_look_bankable (0–1),
                 avg_score, suggested_product, representative_profile, data_source}]   (no per-person endpoint)
GET  /presets  → [{name, story, profile}]   ("Amina's customers", hand-made)
POST /decisions {subject_id (preset or cohort id), decision:"accept"|"edit"|"reject", edited_text?, officer?} → {id, saved_at}
GET  /health   → {status, model_versions, artifact_hash (model+metrics+cohorts), artifacts, bankable_bar, bankable_bar_by_country, bar_policy, bankable_bar_source, stubs}
```

---

## 6. Timeline

Assumes the deadline is 10:59 PM 30 Nov UTC+0. If it's later, keep the order and stretch the hours.

| When | Milestone | Gate |
|---|---|---|
| **Kickoff +1h** | Confirm deadline and format; assign owners; repo skeleton + `.gitignore`; chase ES microdata; check for ES green aggregates | Owners in table; B plan chosen (B-1 or B-2) |
| **28/11** | Zindi ETL + EDA; LogReg baseline with CV | `metrics.json` v0 |
| **28/11** | LightGBM + SHAP + OOF priority list; `/score` + `/explain`; page 1 working locally | Score a profile end to end |
| **29/11** | **Deploy A-Africa**; Priority Portfolio page; fairness table | ✅ **Must-have done** (cut-rule checkpoint) |
| **29/11** | B-2 country 2×2 (Y%); A-Global; Country Lens if on track | Real Y% statistic |
| **29/11** | B-3 synthetic demo (only if everything above is done); README, MODEL_CARD, slides, video; phone test | — |
| **Deadline −3h** | **Submit.** Freeze scope. | Confirmation received |
| 30 Nov–4 Dec | Share the live demo link; bug fixes only if rules allow; swap in ES microdata if approved and allowed | — |
| 5–6 Dec | If in the top 10: rehearse (live demo within 60 s), Q&A on data, bias and synthetic labelling | — |

---

## 7. Definition of done

- [ ] Public UI URL + API URL open on a phone
- [ ] `pytest` passes (ETL schemas, `/score` happy path + bad input → 422)
- [ ] `metrics.json`: CV and holdout PR-AUC, ROC-AUC, recall@k for LogReg vs LightGBM (Africa; Global if done), plus fairness table
- [ ] Priority cohorts built from out-of-fold scores; cohorts under 20 suppressed; `tests/test_data_policy.py` passes
- [ ] Every API response and UI chart shows its `data_source`; synthetic data carries a visible banner
- [ ] README: setup, "Get the data" (sources, paths, dates, `make check-data`), architecture diagram, demo links
- [ ] MODEL_CARD.md: data (incl. 2016–18 vs 2024 gap, 4-country scope), intended use (decision support only), metrics, fairness, limits, synthetic-data note
- [ ] 8–10 slides, 2–3 min video, voting blurb with X% and Y% from real data
- [ ] Template explanations work with the LLM switched off

---

## 8. Risks

| Risk | Mitigation |
|---|---|
| Deadline is 30 Nov (~36h) | Deploy A-Africa on day 2 morning; enforce the cut rule |
| Feature leakage inflates metrics | Follow the feature policy in §2.2; review feature lists before training |
| Zindi data is 2016–18 | State it; use A-Global (2024) as the up-to-date cross-check |
| Zindi codings differ by country (EDA): Tanzania urban/rural looks inverted; `job_type` categories missing in TZ/UG | Keep `country` as a feature so trees learn the interactions; no hand-fixing; skip TZ location in explanations; per-country job map for Findex harmonisation; document in MODEL_CARD |
| Zindi test file has no labels | CV + holdout on Train only |
| ES microdata not approved | B-2 country 2×2 from published aggregates, stated openly |
| Published green aggregates are thin | Reduced Green Score from what exists; list the countries covered; call it a proxy |
| Synthetic data mistaken for real | File name, `is_synthetic` column, API `data_source`, UI banner, never used in statistics |
| "Green Score is made up" | Publish formula and weights, PCA check, sensitivity test |
| Bias questions | No gender feature; fairness table; human Accept/Edit/Reject |
| Render cold start or LLM failure | Ping `/health` beforehand; template fallback; pre-recorded video |

---

## 9. Open questions for kickoff
1. Exact submission deadline, format, and whether repo updates are allowed during voting.
2. Does the official case study provide its own data?
3. Owners for workstreams 1–10, and who presents.
4. Findex codebook: phone-ownership variable in `con*`, and missing-value codes.
5. Enterprise Surveys: microdata status; which green indicators are published as country aggregates; exact codes and options for `ge7b`, `ge8b` and the finance items in the chosen survey round.
6. ✅ **Decided (2026-11-28): option (a), with a cohort view instead of a per-person list.**
   - No per-person priority list is deployed. The full list stays local-only and appears in the demo video.
   - `artifacts/priority_cohorts.parquet` (committed) groups the unbanked by `country × location_type × cellphone_access × job_type` (alternative: `education_level` instead of `job_type`). Columns: `n_unbanked`, `share_look_bankable` (X% as a 0–1 share), `avg_score`, `suggested_product`, `representative_profile` (mode of each categorical feature, rounded median of numeric ones), `data_source`. Cohorts with fewer than 20 people are suppressed.
   - Priority Portfolio shows the cohort table with filters. Clicking a cohort sends its `representative_profile` to `/explain` and shows the live score and SHAP explanation, so the page stays interactive when deployed.
   - Score a Profile gets 3–5 hand-made presets ("Amina's customers") for one-click tries.
   - `country_clusters.parquet` is committed too: it is country-level and comes from published Findex and FAS indicators.
   - Enforcement: an explicit `.gitignore` allow-list plus `tests/test_data_policy.py`.
   - **Pitch framing:** loan officers pick customer *segments* for outreach campaigns; they don't call individual survey respondents.
