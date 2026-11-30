# GreenLend Copilot

**An AI copilot for loan officers in emerging markets.** It finds people who are underserved but likely to adopt formal finance, shows where green lending should start, and explains every score in plain words. The officer always makes the final decision.

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Team 240 (Hà, Ramsey, Refilwe)

| | Link |
|---|---|
| 🖥️ **Live app** (Streamlit) | https://10alytics-greenlend-1.streamlit.app |
| ⚙️ **Live API** (FastAPI on Render) | https://greenlend-api.onrender.com · interactive docs at [`/docs`](https://greenlend-api.onrender.com/docs) · status at [`/health`](https://greenlend-api.onrender.com/health) |
| 🎬 **Demo video** (2 min) | _link added at submission_ |
| 📊 **Slides** | _link added at submission_ |

> The API runs on Render's free tier and sleeps when idle, so the first request can take about 30 s. The app never waits for it: if the API is slow, the app scores **in-process** with the same code and model files, and the footer shows "Local mode".

---

## Contents

1. [The problem](#1-the-problem)
2. [What GreenLend does](#2-what-greenlend-does)
3. [Key results](#3-key-results)
4. [Architecture](#4-architecture)
5. [Data sources](#5-data-sources)
6. [Setup and run](#6-setup-and-run)
7. [API](#7-api)
8. [Responsible AI: fairness, privacy and limits](#8-responsible-ai-fairness-privacy-and-limits)
9. [Repo layout](#9-repo-layout)
10. [Team and documents](#10-team-and-documents)

---

## 1. The problem

Meet **Amina, a loan officer in Nairobi.** Every week she has to decide whom to approach first. Most of her customers don't have a credit history. She has no time to read surveys, and she can't defend a decision that comes from a black box.

Two questions matter to her bank:
- **Inclusion:** which unbanked people are most likely to open and use a first formal product, and which product should she offer?
- **Green lending:** where should the bank start green credit lines, given that firms that most need finance are not always the ones already adopting green practices?

## 2. What GreenLend does

| Screen | What Amina sees |
|---|---|
| **Home** | A quick score, today's top groups to approach, and her decision history (it comes back when she signs in again) |
| **Score a profile** | One person's **inclusion score (0–100)** against the bankable bar for their country, the 3 signals that raise it and the 3 that lower it, and a **suggested first product**. She can then **Accept, Edit or Reject** the suggestion. Five sample customers (Wanjiru, Joseph, Grace, Daniel, Esther) are one click away. A custom profile gets a customer reference such as `KE-482913`, never a name |
| **Priority portfolio** | **Groups** of unbanked people (country × location × phone × job, at least 20 people each), ranked by how many look bankable. Click a group to see a typical person and why. Includes the **fairness check** and the **Finance Gap × Green matrix** |
| **Country Lens** | Sub-Saharan countries clustered by inclusion and financial infrastructure, and **where to launch next** |

How it works, in one paragraph: a LightGBM model trained on 23,524 survey answers (Kenya, Rwanda, Tanzania, Uganda) scores each person. SHAP turns the score into reasons, and a template turns the reasons into a sentence. A Claude rewrite (**on in the demo**) makes that sentence read naturally: it must answer within 3 s and pass a guardrail, otherwise the template is shown. The app labels it "AI-written". Gender is **never** a model input: the API rejects it, and the core strips it. It is used only to audit fairness.

## 3. Key results

All numbers come from the committed artifacts (`artifacts/metrics.json`, `metrics_global.json`, `green_checks.json`, `country_clusters.json`) and are reproduced by `make verify`.

### Model A, Africa (Zindi, 4 countries, 2016–18)

| Metric (hold-out, 4,705 people) | LightGBM | Baseline (logistic regression) |
|---|---|---|
| **PR-AUC** (primary; base rate 14.1%) | **0.547** | 0.531 |
| ROC-AUC | 0.846 | 0.837 |
| Recall in the top 10% | 0.421 | 0.432 |
| 5-fold CV PR-AUC | 0.577 ± 0.011 | 0.565 ± 0.007 |

- **Bankable bar**, per country: the median out-of-fold score of people who already have an account. Kenya 82 · Rwanda 60 · Tanzania 76 · Uganda 68 (out of 100).
- **Headline: 7.0% of the unbanked look bankable.** That is 1,406 of 20,212 unbanked people in the survey who score like account holders in their country. It ranges from 1% with a strict bar to 26% with a lenient one.
- **81 priority groups** for outreach, each with at least 20 people, covering 19,984 unbanked people.

### Fairness (hold-out recall at the bankable bar)

| Gap | One global bar | Bar per country (deployed) |
|---|---|---|
| Country | 28.7 pts ⚠ | **3.2 pts ✅** |
| Gender (female 41.9% vs male 53.5%) | 11.9 pts ⚠ | 11.6 pts ⚠ |
| Location (rural 35.3% vs urban 62.7%) | 29.4 pts ⚠ | 27.4 pts ⚠ |

A bar per country closes the country gap. It does not close the gender or rural gaps, because those exist *inside* each country. We show this instead of hiding it. The portfolio's Rural filter lets Amina rank rural groups on their own, so they aren't crowded out by urban ones. Details: [docs/LIMITS.md §C](docs/LIMITS.md).

### Green lending (component B, Enterprise Surveys microdata)

- 3,300 firms in 5 African countries (Kenya 2025, Uganda 2025, Ghana 2023, Rwanda 2023, Tanzania 2023), survey-weighted.
- Each firm gets a **Finance Gap Score** (4 credit-constraint items) and a **Green Score** (CO₂ monitoring, energy-management measures, electricity intensity), which place it in a 2×2 matrix.
- **23.2% of firms are a priority for green lending** (high finance gap and high green practice). By country: Tanzania 45.1% · Uganda 25.7% · Kenya 17.3% · Ghana 15.0% · Rwanda 13.6%.
- Robust: changing any weight by ±20% moves at most 1.9% of firms to another quadrant.

### Country Lens

- k-means (k = 4, chosen by silhouette) on 35 Sub-Saharan countries: account ownership, mobile money, gender gap, bank branches, ATMs and mobile-money agents (Findex 2024 + IMF FAS).
- **Where next: Tanzania.** It is in a mobile-led cluster and has the most firms that are a priority for green lending.

### Model A-Global (scale path)

- The same pipeline on **Global Findex 2025: 144,090 people in 140 economies**, survey-weighted. Hold-out ROC-AUC **0.877**, PR-AUC 0.945 (base rate 71%).
- **Served by the same API:** `/score` and `/explain` take `"model": "global"`, with a bar per economy (weighted median out-of-fold score of account holders: Kenya 88 · Uganda 66 · Tanzania 46). The app's screens stay on Model A Africa.
- **Kenya, then and now:**
  - In 2016–18, a mobile phone was the strongest signal of having a bank account (27% of the explanation).
  - In 2024, about 90% of Kenyan adults have an account (Findex counts mobile money), and work (28%), education (24%) and income (16%) decide who is still left out.
  - The targets differ, so this compares drivers, not rates.

![Kenya driver comparison](docs/kenya_driver_comparison.png)

## 4. Architecture

**Train offline, serve online.** Heavy work (ETL, training, SHAP, clustering, the green matrix) runs once on a laptop and writes versioned files to `artifacts/`. The deployed API and app only load those files, so they start fast, never retrain, and every screen shows the same numbers.

```mermaid
flowchart LR
  subgraph OFF["Offline · laptop · make pipeline"]
    SRC[("dataset/<br/>Zindi · Findex · IMF FAS · Enterprise Surveys<br/>(not in git)")]
    ETL["ETL + Pandera validation<br/>etl_zindi · etl_findex · etl_es"]
    TRAIN["train_a / train_global<br/>LogReg vs LightGBM · CV · fairness"]
    GREEN["green.py · countries.py<br/>2×2 matrix · k-means"]
    SRC --> ETL --> TRAIN & GREEN
  end

  ART[("artifacts/ (in git)<br/>model_a_*.joblib · metrics*.json · manifest.json<br/>aggregate tables only, n ≥ 20")]
  TRAIN & GREEN --> ART

  subgraph CORE["greenlend.service (one core, two doors)"]
    SVC["score · explain (SHAP + template) · cohorts · presets"]
    LLM["LLM rewrite (optional)<br/>3 s timeout · guardrail · template fallback"]
    SVC -.-> LLM
  end
  ART --> SVC

  API["FastAPI on Render<br/>/score /explain /economies /cohorts /presets /decisions /health"]
  UI["Streamlit Cloud<br/>Home · Score · Portfolio · Country Lens"]
  DB[("decisions.sqlite<br/>subject id + decision only")]

  SVC --> API
  UI -- "HTTP (3 s connect / 8 s read)" --> API
  UI -. "API asleep or slow: local mode" .-> SVC
  API --> DB
  Amina((Amina)) --> UI
```

Design rules that keep it reliable:

1. **One preprocessing object.** Encoding lives inside the saved scikit-learn `Pipeline`, so serving always matches training.
2. **One source for categories.** `schemas.py` feeds both Pandera (data) and Pydantic (API). An unknown value returns 422 instead of a silent wrong score.
3. **One service, two doors.** All logic lives in `greenlend.service`. FastAPI is a thin wrapper, and the app falls back to the same service in-process, so a cold start can't break the demo.
4. **Provenance everywhere.** Every response carries `model_version` and `data_source`. `manifest.json` records the sha256 of every raw file and artifact, plus library versions, and `/health` reports them.
5. **Score, not probability.** The output is a ranking score, shown 0–100 with the caption "for ranking, not a probability".
6. **Human in the loop.** Every suggestion ends in Accept, Edit or Reject, logged with the subject id only.

More detail: [PLAN.md §3](PLAN.md).

## 5. Data sources

**No raw or row-level data is in this repo** (source licences, and size). Git LFS is not used. Download the files into `dataset/` with **exactly these names**, then run `make check-data`.

| Expected path | Source | Where to get it | Used for |
|---|---|---|---|
| `dataset/Financial_Inclusion_in_Africa_Train.csv` | Zindi, *Financial Inclusion in Africa* | [zindi.africa/competitions/financial-inclusion-in-africa](https://zindi.africa/competitions/financial-inclusion-in-africa) → Data (login; rename `Train.csv`) | Model A Africa |
| `dataset/Financial_Inclusion_in_Africa_Test.csv` | Same | Same → `Test.csv` | — |
| `dataset/Financial_Inclusion_in_Africa_VariableDefinitions.csv` | Same | Same → `VariableDefinitions.csv` | Codebook |
| `dataset/findex_microdata_2025_labelled_update112425.csv` | World Bank, Global Findex 2025 microdata (update of 2025-11-24) | [World Bank Microdata Library](https://microdata.worldbank.org) → "Global Findex 2025" (registration) | Model A-Global |
| `dataset/Findex_Country_Level.xlsx` | World Bank, Global Findex 2025 country-level database | [worldbank.org/en/publication/globalfindex](https://www.worldbank.org/en/publication/globalfindex) → Data | Country Lens |
| `dataset/Financial_Access_Survey.csv` | IMF, Financial Access Survey (FAS 9.0.0) | [data.imf.org](https://data.imf.org) → Financial Access Survey → all countries, all years (CSV) | Country Lens |
| `dataset/es-{Kenya-2025,Uganda-2025,Rwanda-2023,Tanzania-2023,Ghana-2023,Philippines-2023}-full-data.dta` | World Bank, Enterprise Surveys (full data, Stata) | [World Bank Microdata Library](https://microdata.worldbank.org) or [enterprisesurveys.org](https://www.enterprisesurveys.org) → Data (registration) | Green matrix |

All files were downloaded on 2026-11-28. Enterprise Surveys variables and codes: [docs/es_codebook.md](docs/es_codebook.md).

`make check-data` compares each file's size and sha256 with [`artifacts/manifest.json`](artifacts/manifest.json):
- `OK`: the file is byte-identical.
- `MISSING`: download it.
- `MISMATCH`: you have a different version, so re-download it.

### What is and isn't in git

[`tests/test_data_policy.py`](tests/test_data_policy.py) enforces these rules on every tracked parquet:
- `artifacts/` has an explicit allow-list (see `.gitignore`);
- every committed table has a `data_source` column;
- groups with fewer than 20 people are suppressed.

| Path | In git? | Contents |
|---|---|---|
| `dataset/`, `data/processed/` | ❌ | Raw downloads and cleaned row-level tables (`make etl`) |
| `artifacts/model_a_africa.joblib`, `model_a_global.joblib` | ✅ | Trained pipelines (no training rows; the SHAP explainer is rebuilt at startup) |
| `artifacts/*.json` | ✅ | `manifest.json`, `metrics.json`, `metrics_global.json`, `green_checks.json`, `country_clusters.json` |
| `artifacts/priority_cohorts.parquet` | ✅ | Unbanked groups, n ≥ 20 (`data_source = zindi_financial_inclusion_africa`) |
| `artifacts/green_matrix_country.parquet` | ✅ | Country-level Finance Gap × Green (`es_microdata`) |
| `artifacts/country_clusters.parquet` | ✅ | Country clusters (`findex_2024_country+imf_fas`) |
| `artifacts/llm/rewrites.json` | ✅ | AI rewrites of the preset and top-group explanations, reviewed by a person (template text only, no profiles) |
| `artifacts/priority_list.parquet`, `decisions.sqlite` | ❌ | Per-person list and decision log, local only |
| `.env` | ❌ | API key (template: `.env.example`) |

## 6. Setup and run

Requirements: **Python 3.12** (`.python-version`). On macOS, LightGBM needs `libomp`; on Linux it needs `libgomp1` (already in `packages.txt` for Streamlit Cloud).

```bash
git clone https://github.com/240-greenlend/10alytics-greenlend.git && cd 10alytics-greenlend
python3.12 -m venv .venv && source .venv/bin/activate
brew install libomp                                   # macOS only
pip install -r requirements.txt && pip install -e .   # versions are pinned: the model is a pickle
```

**Run the demo with no data download:** the committed artifacts are enough.

```bash
make api     # FastAPI on http://127.0.0.1:8000 (docs at /docs)
make ui      # Streamlit on http://localhost:8501 (uses the API if API_URL is set, else local mode)
make test    # pytest: contracts, data policy, artifact hashes, fairness, API, UI
```

**Rebuild everything from the raw data** (after downloading it, see §5):

| Command | Does |
|---|---|
| `make check-data` | Check the downloads against the recorded sha256 |
| `make pipeline` | ETL → train Model A Africa → priority groups |
| `make verify` | Rerun training and priority in a temp folder; must reproduce `artifacts/` exactly |
| `make global` | Findex ETL + Model A-Global + Kenya driver chart |
| `make green` | Enterprise Surveys ETL + Finance Gap × Green matrix |
| `make countries` | Country Lens clusters (runs `green` first) |
| `make inspect` | Print the model's metrics and sample explanations |

**Optional AI rewrite of the explanation (Step 17):** off by default in the code; **on in the demo** (`LLM_ENABLED=true` on Render, `/health → llm.enabled: true, prebuilt: 15`).

```bash
cp .env.example .env     # gitignored: paste the key into ANTHROPIC_API_KEY= and set LLM_ENABLED=true
make api                 # the Makefile loads .env; /explain returns source "llm" when a rewrite passes the guardrail
```

Pre-built rewrites for the demo, so the presets and top groups never wait on (or pay for) a live call:

```bash
make llm-cache ARGS="--dry-run"   # show the templates that would be sent (no call)
make llm-cache                    # presets + top 10 groups → artifacts/llm/rewrites.json
# read every entry, set "reviewed": true on the good ones (or ARGS="--approve"), then commit the file
```

- Only reviewed entries whose template is unchanged are served.
- A timeout (3 s), an error or a rejected rewrite falls back to the template.
- `/health → llm` shows whether the layer is on, how many pre-built rewrites are loaded, and the counters.
- On Render, set `ANTHROPIC_API_KEY` as a secret, then `LLM_ENABLED=true`.
- When it is on, only the template paragraph is sent to the model provider: no gender, no IDs, no raw profile.

**Changing a library version:** scikit-learn and LightGBM must match `manifest.json → environment`. To upgrade, edit the pins in `requirements.txt`, run `make pipeline`, and commit both together.

**Deploy:**
- Repo: `240-greenlend/10alytics-greenlend` (public).
- API: `render.yaml` (Blueprint). The secret `ANTHROPIC_API_KEY` and `LLM_ENABLED=true` are set in the Render dashboard.
- UI: Streamlit Cloud, main file `app/Home.py`, secret `API_URL = "https://greenlend-api.onrender.com"`.
- A GitHub Action (`keep-awake.yml`) pings `/health` every 10 minutes.

## 7. API

Full contract: [docs/api_contract.md](docs/api_contract.md).

| Endpoint | Does |
|---|---|
| `POST /score` | Inclusion score, segment, bankable bar for the person's country, model version |
| `POST /explain` | Score + top 3 positive and negative reasons + text + suggested product |
| `GET /cohorts?country=&location=&phone=&job=&limit=` | Priority groups (n ≥ 20), most reachable first |
| `GET /presets` | The five sample customers |
| `POST /decisions` | Log Accept / Edit / Reject (subject id only, never a profile) |
| `GET /decisions?officer=&limit=` | An officer's decision history, newest first (subject ids and decisions only). Public in the demo, see [LIMITS E3](docs/LIMITS.md) |
| `GET /health` | Model versions, artifact hashes, bars, library check, LLM status |
| `POST /score`, `POST /explain` with `"model": "global"` | A-Global (Findex 2025, 140 economies): 7 Findex fields, bar per economy. See [api_contract §3.1](docs/api_contract.md) |
| `GET /economies` | The 140 economies A-Global accepts (ISO3, name, bankable bar, `data_source`) |

```bash
curl -s -X POST https://greenlend-api.onrender.com/explain -H 'Content-Type: application/json' -d '{
  "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
  "household_size": 4, "age_of_respondent": 34, "relationship_with_head": "Head of Household",
  "marital_status": "Married/Living together", "education_level": "Secondary education",
  "job_type": "Self employed"}'
```

The response contains `"inclusion_score": 0.8877`, `"segment": "underserved_likely"`, `"bankable_bar": 0.8237`, the reasons, and `"suggested_product": "Micro-loan (via mobile money)"`. Sending `gender_of_respondent` returns **422**.

A-Global example: `{"model": "global", "economy": "KEN", "location_type": "Rural", "phone": "Yes", "education": "Secondary", "work": "In workforce", "income": "Q2", "age": 34}` returns a score of 90/100 against Kenya's bar of 88, and suggests "Micro-loan (via mobile money)".

## 8. Responsible AI: fairness, privacy and limits

- **Adoption, not creditworthiness.** The model predicts who is likely to open and use an account, not who will repay a loan. The score ranks people; it is not a probability.
- **Gender is never a model input.** It is blocked at the API (422) and stripped in the core. It is used only to audit outcomes (§3, Fairness).
- **Segments, not individuals.** The deployed app shows groups of 20 or more people. The per-person list exists only on a laptop and is never deployed.
- **Human in the loop.** Every suggestion is a proposal that the officer accepts, edits or rejects.
- **No customer names, by design.** A decision is saved against a reference (`preset-wanjiru`, or `custom-KE-482913` for a custom profile), never a name, a profile or a score (only an edited text, if the officer edits it). In a bank, the reference would be the customer ID from its own system.
- **Demo sign-in is a name, not an account.** The decision history is visible to anyone who uses the same name. It never holds profiles, and a redeploy wipes it. Production would add the bank's login and a proper database.
- **Explanations say "signals", not "because".** SHAP shows correlation, not cause. The text comes from a template. In the demo a Claude rewrite rephrases it:
  - it must keep the score and the product, and can't use words like "probability" or "because"; otherwise the template is shown;
  - the 15 pre-built rewrites (5 sample customers, top 10 groups) were read by a person, and 3 were redone;
  - any other rewrite is live, so the app labels it "AI-written" (`source: "llm"`).
- **Known limits:**
  - the training data is a 2016–18 survey of four countries;
  - Tanzania's urban/rural flag looks inverted, so location is never given as a reason there;
  - LightGBM beats the baseline only slightly (+0.017 PR-AUC, 95% CI includes 0);
  - the survey records **one job type per person**, but real livelihoods are often mixed (farming plus trading, remittances), so the score and the product rule see only part of someone's income; the officer can edit the product;
  - the Green Score is a proxy built from 3 survey items;
  - Rwanda's country data is from 2017.

  Full list, with the wording we avoid: [docs/LIMITS.md](docs/LIMITS.md).

## 9. Repo layout

```
app/                Streamlit UI: Home.py, app_pages/ (home, score, portfolio, country_lens),
                    components/green_matrix.py, api_client.py (API first, local fallback)
src/greenlend/      schemas · etl_zindi · etl_findex · etl_es · train_a · train_global · priority
                    explain (SHAP + templates) · llm (optional) · green · countries · service · api · artifacts
artifacts/          committed models, metrics, manifest and aggregate tables (allow-list)
docs/               api_contract · LIMITS · es_codebook · TRAINING · MANUAL_TEST · charts
scripts/            check_data · verify_pipeline · inspect_model · smoke_demo · build_llm_cache
tests/              pytest suite (contracts, data policy, artifacts, models, API, UI)
notebooks/          EDA
```

## 10. Team and documents

| Member | Role |
|---|---|
| **Hà** | Models (A-Africa, A-Global), SHAP explanations, service layer, artifacts and reproducibility, LLM layer |
| **Ramsey** | FastAPI, Streamlit UI, deployment (Render, Streamlit Cloud), slides and video |
| **Refilwe** | Enterprise Surveys ETL, Finance Gap × Green matrix, Country Lens, documentation |

Documents:
- [PLAN.md](PLAN.md): scope, data, architecture.
- [BUILD_STEPS.md](BUILD_STEPS.md): step-by-step build guide.
- [docs/api_contract.md](docs/api_contract.md): the service and API contract.
- [MODEL_CARD.md](MODEL_CARD.md): model card (intended use, data, metrics, fairness, limits).
- [docs/LIMITS.md](docs/LIMITS.md): limits and fairness.
- [docs/TRAINING.md](docs/TRAINING.md): how the models are trained.
- [docs/MANUAL_TEST.md](docs/MANUAL_TEST.md): manual test guide.
