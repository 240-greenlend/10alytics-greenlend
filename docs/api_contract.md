# API contract: `greenlend.service` ↔ FastAPI ↔ Streamlit

**Owner:** Hà (service) · **Consumers:** Ramsey (API Step 9, UI Step 10) · **Status:** v1.2, 2026-11-30 (v1.1 added `model="global"` §3.1 and `GET /economies`; v1.2 adds `GET /decisions` §4.7, `data_source` on `/economies`, and `llm` in `/health`; nothing in v1 changed)

This file is the agreement between the model side and the API/UI side. Build against it now: `service.py` already returns these shapes. Since Step 7 nothing is stubbed (`health()["stubs"] == []`). If a method is ever stubbed again, only the **values** change, never the keys.

- Code: [`src/greenlend/service.py`](../src/greenlend/service.py)
- Contract tests: [`tests/test_service.py`](../tests/test_service.py). If you need a shape change, change this file, the test and the service together, and tell the other side.
- Design rules: [PLAN.md §3.3](../PLAN.md) (one service and two doors, one operating point, inclusion score rather than probability)

---

## 1. Status: what is real today

| Method | Status | Becomes real in |
|---|---|---|
| `score()` | ✅ **Real**: trained model + `bankable_bar` from `metrics.json` | (done) |
| `explain()` | ✅ **Real**: SHAP top-3 reasons from the deployed model + template text + product rule. `source: "template"`, or `"llm"` when the Claude rewrite passes the guardrail (on in the demo) | (done, Steps 7 and 17) |
| `cohorts()` | ✅ **Real**: 81 cohorts from `artifacts/priority_cohorts.parquet` (built by `make priority`). Falls back to 3 stub rows (`data_source: "stub_example"`) only if the file is missing | (done, Step 6) |
| `presets()` | ✅ **Real**: 5 hand-made profiles in [`presets.py`](../src/greenlend/presets.py) | (done) |
| `health()` | ✅ **Real**; `stubs` lists what is still stubbed | (done) |
| `/decisions` | ✅ **Real**, API only (SQLite): `POST` saves a decision (§4.6), `GET ?officer=` returns an officer's history (§4.7). In local mode the UI keeps decisions in `st.session_state` + CSV download | (done, Step 9, PRs #3 and #17) |
| `model="global"` | ✅ **Real**: A-Global on Findex 2025 (140 economies), its own input fields (§3.1), bar per economy. Loaded only if `model_a_global.joblib` and a `metrics_global.json` with `bankable_bar_by_economy` exist; otherwise `UnknownModelError` as before | (done, Step 13 item 5) |
| `economies()` | ✅ **Real**: `GET /economies`, the economies `model="global"` accepts | (done, Step 13 item 5) |

The UI can read `health()["stubs"]` to show a small "preview data" badge while stubs remain.

---

## 2. Using the service (Python)

```python
from greenlend.service import get_service, InvalidProfileError, UnknownModelError

svc = get_service()           # cached; loads the model once per process (~0.5 s)
svc.score(profile)            # -> dict (§4.1)
svc.explain(profile)          # -> dict (§4.2)
svc.cohorts(country="Kenya", location=None, phone=None, job=None, limit=50)  # -> list[dict] (§4.3)
svc.presets()                 # -> list[dict] (§4.4)
svc.health()                  # -> dict (§4.5)
```

- Artifacts are read from `ARTIFACT_DIR` (env var), defaulting to `artifacts/` in the repo.
- Every method returns plain Python `dict`/`list` copies: no numpy scalars, no NaN (`NaN` → `None`). FastAPI can return them as they are, with or without a `response_model`; `json.dumps(..., allow_nan=False)` is tested.
- Inputs may contain numpy scalars (`np.int64`, `np.float64`, `np.str_`), e.g. a profile built from a DataFrame row. `NaN`, `inf`, `None` and booleans are rejected.
- The service does **no** web work: no HTTP, no SQLite, no Streamlit.

---

## 3. Input: the profile

Every `score` / `explain` call takes one profile with **exactly these 9 fields**. Allowed values come from [`schemas.py`](../src/greenlend/schemas.py); build the Pydantic `ProfileIn` `Literal[...]` fields from those lists, never by hand.

| Field | Type | Allowed values |
|---|---|---|
| `country` | str | `schemas.COUNTRIES`: Kenya, Rwanda, Tanzania, Uganda |
| `location_type` | str | `schemas.LOCATION`: Rural, Urban |
| `cellphone_access` | str | `schemas.YES_NO`: Yes, No |
| `relationship_with_head` | str | `schemas.RELATIONSHIP` (6 values) |
| `marital_status` | str | `schemas.MARITAL` (5 values; spellings as in the data, e.g. `Divorced/Seperated`) |
| `education_level` | str | `schemas.EDUCATION` (6 values) |
| `job_type` | str | `schemas.JOB` (10 values) |
| `age_of_respondent` | int | 16–100 |
| `household_size` | int | 1–30 |

Optional, outside the profile: `model: "africa" | "global"` (default `"africa"`). `"global"` takes **different fields**, see §3.1.

Rules:
- **Gender is not an input, and it is enforced in two layers:**
  - **API: blocked.** `ProfileIn` uses `model_config = ConfigDict(extra="forbid")`, so any unknown key, including `gender_of_respondent` (or `gender`), returns **422**.
  - **Service: stripped.** `validate_profile()` keeps only the 9 model features and silently drops everything else. This covers callers that skip the API (the UI in local mode, notebooks).
  - Gender is used **only** offline, to audit fairness (`metrics.json → fairness_at_bankable_bar`).
  - Pitch line: "Gender is blocked at the API and stripped in the core. We only use it to audit fairness."
- Numbers must be whole numbers in range. `"34"` (string) and `2.5` are rejected.
- Don't "fix" dataset spellings (`Dont know`, `Seperated`): the model was trained on them.

Example (preset "Wanjiru, 34, Nairobi trader"):
```json
{"country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes",
 "household_size": 4, "age_of_respondent": 34,
 "relationship_with_head": "Head of Household", "marital_status": "Married/Living together",
 "education_level": "Secondary education", "job_type": "Self employed"}
```

---

### 3.1 `model: "global"` (A-Global, Findex 2025)

Send `model: "global"` **with these 7 fields instead of the 9 above** (Findex has no job type, household role or household size). The API picks the input model from `model`: `"global"` → `GlobalProfileIn`, anything else → `ProfileIn`, so Model A Africa requests and their 422s are unchanged.

| Field | Type | Allowed values |
|---|---|---|
| `economy` | str | ISO3 code, one of the 140 in `GET /economies` (e.g. `KEN`, `TZA`, `UGA`, `NGA`, `IND`). Rwanda is not in Findex 2025 |
| `location_type` | str | Rural, Urban, Unknown |
| `phone` | str | Yes, No, Unknown |
| `education` | str | Primary or less, Secondary, Tertiary, Unknown |
| `work` | str | In workforce, Out of workforce, Unknown |
| `income` | str | Q1 (poorest), Q2, Q3, Q4, Q5 (richest), Unknown (household income quintile **within the economy**) |
| `age` | int | 15–100 |

`Unknown` = missing, don't know or refused in the survey. Lists: `schemas.GLOBAL_CATEGORIES`, `schemas.GLOBAL_AGE_RANGE`.

```json
{"model": "global", "economy": "KEN", "location_type": "Rural", "phone": "Yes",
 "education": "Secondary", "work": "In workforce", "income": "Q2", "age": 34}
```

- Same output keys as §4.1 and §4.2. Differences: `model: "global"`, `model_version: "global-…"`, `data_source: "worldbank_findex_2025_microdata"`, `bankable_bar` is **this economy's** bar (weighted median out-of-fold score of account holders; Kenya 0.876 · Tanzania 0.459 · Uganda 0.657), and the text says "bankable bar for Kenya" (economy name).
- Reasons come from `location_type, phone, education, work, income, age`; `economy` is context and never a reason.
- Product rule (`explain.suggest_product_global`), same product names as §4.2.1: in the workforce → Micro-loan (+ "(via mobile money)" with a phone) · phone → Mobile-money wallet / savings · otherwise → Group savings (chama) onboarding. Findex can't tell formal jobs or farming apart, so no salary account or agri loan.
- Gender is blocked in the same two layers (`extra="forbid"` → 422; `validate_global_profile()` strips it).
- A Zindi profile with `model: "global"`, or Findex fields without it, is a **422**.
- `/cohorts`, `/presets` and the Portfolio stay Model A Africa only.

**`GET /economies`** → `[{"economy": "ALB", "name": "Albania", "bankable_bar": 0.4629, "data_source": "worldbank_findex_2025_microdata"}, …]`, 140 rows sorted by name, for a country selector. Empty list if A-Global is not loaded.

## 4. Outputs

### 4.1 `score(profile, model="africa")` → `POST /score`
```json
{
  "inclusion_score": 0.8877,
  "score_type": "ranking_score",
  "segment": "underserved_likely",
  "bankable_bar": 0.8237,
  "bar_policy": "per_country",
  "model": "africa",
  "model_version": "africa-2026-11-28-9c21316",
  "data_source": "zindi_financial_inclusion_africa"
}
```
| Key | Meaning |
|---|---|
| `inclusion_score` | 0–1, 4 decimals. **Ranking score, not a probability.** The UI shows `round(x*100)` as "89 / 100", never with "%". |
| `segment` | `"underserved_likely"` if `inclusion_score >= bankable_bar`, else `"low"`. (`"banked_like"` exists only in the local per-person list.) |
| `bankable_bar` | The operating bar **for this person's country** (PLAN §3.3 rule 9; Kenya 0.824 · Rwanda 0.604 · Tanzania 0.756 · Uganda 0.681). The UI may draw it as a marker. Never recompute it. |
| `bar_policy` | `"per_country"` (default) or `"global"`. The UI caption can say "bar for Kenya". |
| `model_version`, `data_source` | Provenance. Show them in the footer (PLAN §3.3 rule 4). |

### 4.2 `explain(profile, model="africa")` → `POST /explain`
All the `score` keys, plus:
Real output for preset "Wanjiru" (Kenya):
```json
{
  "positives": [
    {"feature": "education_level", "value": "Secondary education", "phrase": "has secondary education", "impact": 0.795},
    {"feature": "cellphone_access", "value": "Yes", "phrase": "has access to a mobile phone", "impact": 0.6344},
    {"feature": "job_type", "value": "Self employed", "phrase": "is self-employed", "impact": 0.3784}
  ],
  "negatives": [],
  "text": "Inclusion score 89/100, at or above the bankable bar for Kenya (82). Signals that raise the score: the person has secondary education, has access to a mobile phone and is self-employed. No strong barriers. Suggested first product: Micro-loan (via mobile money).",
  "suggested_product": "Micro-loan (via mobile money)",
  "source": "template"
}
```
A profile with barriers, e.g. preset "Daniel" (Rwanda): *"Inclusion score 25/100, below the bankable bar for Rwanda (60). Signals that raise the score: the person has access to a mobile phone, is the head of the household and is married or living with a partner. Main barriers: the person is informally employed, has primary education and lives in a rural area. Suggested first product: Mobile-money wallet / savings."*
| Key | Meaning |
|---|---|
| `positives` / `negatives` | 0–3 each, strongest first; either list can be empty. `impact` = summed SHAP value of that feature (log-odds units): positive pushes the score up, negative pushes it down. Values with \|impact\| < 0.05 are left out as noise. |
| `phrase` | Human words for the reason. The UI shows these as two columns. |
| `text` | One paragraph for the score card; editable via Accept / **Edit** / Reject. Format: score and bar (0–100) → "Signals that raise the score: …" → "Main barriers: …" (or "No strong barriers.") → "Suggested first product: …". Never says "probability", "%" or "because". |
| `suggested_product` | Already real. One of `explain.PRODUCTS`: `Basic bank account + salary account`, `Agri input loan (via mobile money)`, `Agri input loan`, `Micro-loan (via mobile money)`, `Micro-loan`, `Mobile-money wallet / savings`, `Group savings (chama) onboarding`. Rule in §4.2.1. |
| `source` | `"template"` or `"llm"`. `"llm"` only when `LLM_ENABLED` is on **and** Claude's rewrite passed the guardrail (same score and product, no banned words) within 3 s. **The UI must show an "AI-written" tag when `source == "llm"`.** All other keys are identical either way; only `text` changes. |

#### 4.2.1 Product rule (`explain.suggest_product`, ordered, first match wins)
**Job is checked before phone.**
1. Formal job (government or private) → `Basic bank account + salary account`
2. Farming → `Agri input loan`; self-employed → `Micro-loan`; add ` (via mobile money)` if the person has a phone
3. Has a phone → `Mobile-money wallet / savings`
4. Otherwise → `Group savings (chama) onboarding`

Persona tests: [`tests/test_explain.py`](../tests/test_explain.py) (Esther the salaried nurse → salary account; farmer with phone → agri input loan via mobile money; remittance-dependent with phone → wallet; no income, no phone → group savings).

Never listed as reasons (their effect still counts in the score):
- `country`: market context, not a trait of the person; the bar is already per country.
- `location_type` for Tanzania profiles: the urban/rural flag looks inverted (EDA §3b).

### 4.3 `cohorts(country, location, phone, job, limit=50)` → `GET /cohorts?country=&location=&phone=&job=&limit=50`
Query names map to service arguments: `location` → `location_type`, `phone` → `cellphone_access`, `job` → `job_type`. Omitted filters mean "all". The result is sorted by estimated reachable people (`share_look_bankable × n_unbanked`, highest first).
```json
[{
  "cohort_id": "KE-Urban-Yes-Self_employed",
  "country": "Kenya", "location_type": "Urban", "cellphone_access": "Yes", "job_type": "Self employed",
  "n_unbanked": 140,
  "share_look_bankable": 0.21,
  "avg_score": 0.55,
  "suggested_product": "Micro-loan (via mobile money)",
  "representative_profile": {"country": "Kenya", "location_type": "Urban", "...": "all 9 profile fields"},
  "data_source": "zindi_financial_inclusion_africa"
}]
```
- `n_unbanked` is always ≥ 20. Smaller cohorts are removed before the file is written.
- **Units:** `share_look_bankable` and `avg_score` are always **shares in [0, 1]**, never percentages (the name says *share* for that reason). The UI formats them: `f"{share:.0%}"` → "21%", `round(avg_score * 100)` → "55". `load_cohorts()` refuses a file with values outside [0, 1], so a `38.0` written by mistake fails at startup, not on screen.
- `representative_profile` is a dict (stored as a JSON string in the parquet; the service parses it). It is a **typical profile, not a real person**, and is always a valid input to `explain()`. That is how a click on a cohort gets a live explanation.
- Stub rows have `data_source: "stub_example"`.
- **There is no per-person endpoint, and there never will be** (data policy).

### 4.4 `presets()` → `GET /presets`
```json
[{"id": "preset-wanjiru", "name": "Wanjiru, 34, Nairobi trader",
  "story": "Runs a market stall in Nairobi, sells by M-Pesa, has never opened a bank account.",
  "profile": {"...": "all 9 profile fields"}}]
```
5 hand-made "Amina's customers" (Wanjiru, Joseph, Grace, Daniel, Esther). `id` is the `subject_id` for `/decisions`.

### 4.5 `health()` → `GET /health`
```json
{"status": "ok", "model_versions": {"africa": "africa-2026-11-28-9c21316", "global": "global-2026-11-30-1f93233"},
 "artifact_hash": "<sha256 over the hashes below>",
 "artifacts": {"model_a_africa.joblib": "<sha256>", "metrics.json": "<sha256>", "priority_cohorts.parquet": "<sha256>"},
 "bankable_bar": 0.7539,
 "bankable_bar_by_country": {"Kenya": 0.8237, "Rwanda": 0.6035, "Tanzania": 0.7557, "Uganda": 0.6809},
 "bar_policy": "per_country", "bankable_bar_source": "oof_5fold",
 "stubs": [],
 "environment_ok": true, "version_mismatches": {}}
```

- `model_versions["global"]` is present only when A-Global is loaded (§3.1). `artifacts` then also lists `model_a_global.joblib` and `metrics_global.json`. The `bankable_bar*` keys here stay Model A Africa's; A-Global's bars are in `GET /economies`.
- `artifact_hash` covers **every file that changes an answer**: model, `metrics.json` (holds `bankable_bar`) and the cohort file (plus the A-Global files when loaded). If any of them changes, the hash changes, so the UI can detect "data updated" even when the model is the same.
- `environment_ok` is false if the running scikit-learn or LightGBM differ from the versions the model was saved with (`manifest.json → environment`). Install the pinned `requirements.txt`. `version_mismatches` lists `{package: {saved_with, running}}`.
- `bankable_bar` in `/health` is the overall median (reference). With `bar_policy: "per_country"` the segment uses `bankable_bar_by_country[country]`, which is also what `/score` returns as `bankable_bar`.
- `bankable_bar_source` says where the bar came from (`oof_5fold` = median out-of-fold score of account holders). The bar and the deployed model come from the same training run; `metrics.json → bankable_bar_check` records that the deployed model flags about X% of the unbanked (reference run: 6.0% vs 7.0%, tolerance 3 pts).

**`llm` block** (Step 17): `{"enabled": true, "model": "claude-opus-5-5", "timeout_s": 3.0, "prebuilt": 15, "stats": {"prebuilt_hit": 5, …}}`. `stats` counts pre-built hits (`prebuilt_hit`), cache hits, live calls (`calls`), rewrites shown (`used`) and each fallback reason (`timeout`, `error:…`, `rejected:…`). It never contains the key.

### 4.6 `POST /decisions` (API only, not in the service)
```
in:  {subject_id: "preset-wanjiru" | "<cohort_id>", decision: "accept"|"edit"|"reject",
      edited_text?: str, officer?: str, model_version: str}
out: {id: int, saved_at: ISO-8601 UTC}
```
Append to `artifacts/decisions.sqlite` (gitignored). Never store a profile or any per-person data, only the subject id.
Custom profiles use `subject_id: "custom"` or `"custom-<reference>"` (e.g. `custom-KE-0042`, a customer reference, never a name).

### 4.7 `GET /decisions?officer=<name>&limit=50` (API only)
```
out: [{id, subject_id, decision, edited_text, officer, model_version, saved_at}]   newest first, limit 1-500
```
The UI loads this at sign-in so history survives a refresh. **Public in this demo:** anyone with the URL can list an officer's subject ids and decisions (never profiles). See LIMITS.

---

## 5. Errors

| Service raises | When | API returns |
|---|---|---|
| (Pydantic, API only) | Unknown key, e.g. `gender_of_respondent` | **422** (gender is blocked at the API) |
| `InvalidProfileError` (subclass of `ValueError`) | Missing field, unknown category, number out of range or not a whole number | **422** with the message (Pydantic normally catches these first) |
| `UnknownModelError` (subclass of `ValueError`) | `model="global"` when A-Global is not loaded (no `model_a_global.joblib`, or an old `metrics_global.json` without bars) | **422** `{"detail": "model 'global' is not available..."}` |
| `InvalidProfileError` | `model="global"` with an unknown `economy` (e.g. `"XXX"`) or a Zindi profile (service call) | **422** with the message |
| `FileNotFoundError` at `get_service()` | Artifacts missing | Startup fails. Run `make train` (Step 8 makes `make pipeline` rebuild everything). |

In local mode, the UI should validate with the same `ProfileIn` before calling the service, then show `InvalidProfileError` messages as a form error.

---

## 6. Change rules

1. **Adding** a key is fine: tell the other side, and update this file and `tests/test_service.py`.
2. **Renaming or removing** a key needs agreement from both Hà and Ramsey first.
3. Score fields stay on the 0–1 scale everywhere. Only the UI multiplies by 100.
4. After code freeze (30/11 04:00 UTC), no contract changes.
