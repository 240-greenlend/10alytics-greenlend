# Tasks and deadlines

Team: **Hà** (model and service), **Ramsey** (API, UI, deploy, slides, video), **Refilwe** (green matrix, Country Lens, docs).
Steps refer to [BUILD_STEPS.md](BUILD_STEPS.md). Times are UTC, with Japan time (Hà, UTC+9) alongside. Rows are in deadline order.

**Status as of 29/11 04:00 UTC:** ✅ done · 🟡 in progress · ☐ not started · ❌ cancelled.
- **Live API:** https://greenlend-api.onrender.com/health returns `ok`, `stubs: []`, model `africa-2026-11-29-9339330` (Steps 5–8 from `main`).
- **On `main`:** Steps 5–9 and 11a (PRs #1, #3, #4, #5).

| ✓ | Step | Task | Owner | Due (UTC) | Japan time (Hà) | Notes |
|---|---|---|---|---|---|---|
| ✅ | 6 | OOF scores, `bankable_bar`, X%, cohort table | Hà | 28/11 11:00 | 28/11 20:00 | Merged. X% = 7.0% (per-country bar), 81 cohorts |
| ✅ | 7 | SHAP + explanation templates + `docs/api_contract.md` | Hà | 28/11 14:00 | 28/11 23:00 | Merged (PR #5). `explain()` is real (`source: "template"`) |
| ✅ | 8 | Artifacts, manifest, pinned versions, data-policy test | Hà | 28/11 15:00 | 29/11 00:00 | Merged (PR #5) |
| ✅ | — | ES microdata check: codebook, PLAN/BUILD_STEPS update, TODOs | Hà | 29/11 04:00 | 29/11 13:00 | Branch `data/enterprise-surveys`: **open a PR and merge it** so Refilwe starts from `main` |
| ✅ | 9 | FastAPI + tests | Ramsey | 29/11 03:00 | 29/11 12:00 | Merged (PR #3, 28/11). `api.py` + `tests/test_api.py`; gender blocked with `extra="forbid"` |
| ✅ | 11a | Deploy the API to Render; set up a ping to keep it awake | Ramsey | 29/11 06:00 | 29/11 15:00 | Merged (PR #4). Live at `greenlend-api.onrender.com`. `keep-awake.yml` pings `/health` every 10 min (last runs green). `LLM_ENABLED` and the API key are still to set (Step 17) |
| ☐ | 12 | **B from ES microdata** (6 countries): `etl_es.py`, `green.py`, Y%, sensitivity checks | Refilwe | 29/11 10:00 | 29/11 19:00 | Not started (no branch yet). ES data checked and the plan updated on branch `data/enterprise-surveys` (not merged yet). Microdata replaces published aggregates; read [docs/es_codebook.md](docs/es_codebook.md). Lock the green matrix column list by 06:00 UTC (draft in BUILD_STEPS 12.5) |
| 🟡 | 10 | Streamlit: Home, Score a Profile, Priority Portfolio (build from the contract / local mode first) | Ramsey | 29/11 12:00 | 29/11 21:00 | Branch `step10/streamlit-integrations`, no PR yet: Score + Portfolio pages, `api_client.py` (API first, local fallback), phone bottom nav, `tests/test_app.py` |
| ☐ | 11b | Deploy the UI to Streamlit Cloud; test on a phone | Ramsey | 29/11 14:00 | 29/11 23:00 | ⛳ Must-have milestone. Set `LLM_ENABLED` and the API key on Render |
| ⛳ | — | **Must-have milestone** (latest cut-rule point: 29/11 17:00 UTC) | Everyone | 29/11 14:00 | 29/11 23:00 | On track: API live; UI (10, 11b) left |
| 🟡 | 13 | A-Global on Findex, **only if ⛳ is met on time** | Hà | 29/11 14:00, drop if late | 29/11 23:00 | Branch `step13/A-Global-Findex`. Items 1–4 done: ETL, weighted LightGBM (ROC-AUC 0.877, 140 economies), region and Kenya metrics, `docs/kenya_driver_comparison.png`. **Item 5 (`model: "global"` in `/score`) not done**, see #TODO Hà |
| ☐ | — | Backup demo video recorded on the deployed app | Ramsey | 29/11 16:00 | 30/11 01:00 | |
| ☐ | 15 | Country Lens: data, clustering, map page | Refilwe | 29/11 16:00 | 30/11 01:00 | ES quadrant tab uses `green_matrix_country.parquet` (6 ES countries) |
| ☐ | 14 | Green matrix + fairness table in the UI | Refilwe | 29/11 20:00 | 30/11 05:00 | Write it as the component `app/components/green_matrix.py`; Ramsey only calls it from page 2 |
| ☐ | 17 | LLM layer: 3 s timeout, fall back to the template, label "AI-written" | Hà | 29/11 20:00 | 30/11 05:00 | Module `llm.py`, called from `explain.py` |
| ☐ | 18 | README + MODEL_CARD (draft) | Refilwe | 29/11 22:00 | 30/11 07:00 | |
| ☐ | 19 | Slides (draft) + call-to-vote pitch | Ramsey | 29/11 22:00 | 30/11 07:00 | |
| ☐ | 17 | Hà merges the LLM layer and sets the API key on Render | Hà | 30/11 01:00 | 30/11 10:00 | |
| ❄️ | — | **Code freeze**: bug fixes only after this point | Everyone | 30/11 04:00 | 30/11 13:00 | |
| ☐ | 18 | README + MODEL_CARD final (Hà re-checks the numbers) | Refilwe + Hà | 30/11 05:00 | 30/11 14:00 | |
| ☐ | 19 | Final slides + 2–3 minute video recorded on the deployed app | Ramsey | 30/11 07:30 | 30/11 16:30 | |
| ☐ | 20 | Submit + test on another device + screenshot the confirmation | Hà | 30/11 08:00 | 30/11 17:00 | |
| 🚨 | — | **Organisers' final deadline** | — | 30/11 10:59 | 30/11 19:59 | |

## Hand-offs to watch

- ~~**Hà → Ramsey:** Step 8 unblocks Step 9.~~ ✅ Done: Steps 8 and 9 are merged and the API is live.
- **Hà → Refilwe:** merge `data/enterprise-surveys` and send the six `es-*.dta` files (not in git). Step 12 can't start without them.
- **Ramsey:** open a PR for `step10/streamlit-integrations`, then Step 11b (Streamlit Cloud + phone test) by 14:00 UTC.
- **Refilwe → Ramsey:** green matrix columns locked by 29/11 06:00; `green_matrix.py` component ready by 29/11 20:00.
- **⛳ at 29/11 14:00:** if it slips, Step 13 (A-Global) is dropped. Nothing is added after the cut-rule point (17:00 UTC).

## Enterprise Surveys update (29/11)

We now have ES **microdata** for Kenya 2025, Uganda 2025, Rwanda 2023, Tanzania 2023, Ghana 2023 and Philippines 2023 (4,302 firms). What it changes:
- **Step 12** builds the 2×2 per firm (B-1) instead of from published aggregates (B-2).
- **Step 16** (synthetic firms, B-3) is cancelled.

Facts that drive the work: [docs/es_codebook.md](docs/es_codebook.md) · formulas: PLAN.md §2.5 · steps: BUILD_STEPS.md Step 12.

Key facts:
- **Green module is reduced.** Only `ge7` (CO2 monitoring), `ge8d` (energy management) and `ge3` (weather damage, a risk flag) exist. **No `ge7b` / `ge8b`.**
- **Two finance layouts.** 2023 files use combined `k82` / `k162`; 2025 files (Kenya, Uganda) use split `k82a`/`k82b` and `k162a`/`k162b`. Electricity cost is `n2b` (annual) in 2023 and `c32b` (monthly) in 2025.
- **Data policy.** The `.dta` files and every per-firm table stay local. Only aggregates go into git: the country table, and cohorts with n ≥ 20 only if added to the allow-list.

### #TODO Hà
- [ ] **Step 13 item 5, not done:** serve A-Global through the API (`/score` with `model: "global"`).
  - `schemas.py` / `api.py`: a second `ProfileIn` with the Findex fields: `economy` (ISO3, 140 values from `metrics_global.json`), `location_type`, `phone`, `education`, `work`, `income`, `age` 15–100. Keep `extra="forbid"`, so gender is still rejected.
  - `service.py`: load `model_a_global.joblib`, add `Explainer(pipe, schemas.GLOBAL_FEATURES)`, and choose the bar for the global model (per economy, as for Africa).
  - Phrases in `explain.py` for the global features. `suggest_product` needs `job_type`, so it needs a global version.
  - Update `docs/api_contract.md` and **agree it with Ramsey first** (adding keys is fine; changing `ProfileIn` is not).
  - Tests: `model="global"` → 200 with the Findex fields; Zindi fields → 422.
  - Only after the ⛳ milestone is safe. The UI does not need it for the demo; the Kenya chart is the slide.

### #TODO Refilwe
- [ ] Pull branch `data/enterprise-surveys`. Get the six `es-*.dta` files from Hà (they are not in git) into `dataset/`, then run `make check-data` (all must be `OK`).
- [ ] Read [docs/es_codebook.md](docs/es_codebook.md), especially §3 (two layouts) and §4 (negative codes = NA).
- [ ] **By 06:00 UTC:** lock the `green_matrix_country.parquet` column list (draft in BUILD_STEPS 12.5) and send it to Ramsey.
- [ ] `src/greenlend/etl_es.py`: harmonise the 2023 and 2025 layouts → `data/processed/es_firms.parquet` (local). Add `make etl-es` and `tests/test_etl_es.py` (row counts per country, the same columns from both layouts).
- [ ] `src/greenlend/green.py`: Finance Gap (4 items) and Green Score (3 items: `ge7`, `ge8d`, electricity cost ÷ sales). Weighted median split **within each country**. `ge3` → separate `climate_risk` flag, never part of the score.
- [ ] Checks → `artifacts/green_checks.json`: PC1 vs weights, ±20% sensitivity (< 10% of firms switch), equal-weight Y%, Y% with solar (Kenya, Uganda), firms dropped per country, ties at the median.
- [ ] **Y% per country** (weighted share in "Priority for green lending"); the headline uses Kenya.
- [ ] Write `artifacts/green_matrix_country.parquet` (`data_source = "es_microdata_aggregated"`). Run `check_table` and `artifacts.finalize()`; `make test` must stay green.
- [ ] Decide with Hà: also commit a sector × size cohort table (n ≥ 20)? It needs a new allow-list line in `.gitignore` **and** `artifacts.COMMITTED_PATTERNS`.
- [ ] `app/components/green_matrix.py` (Step 14). The deployed app shows country points and cohort bubbles; firm points appear only in local runs and the video.
- [ ] LIMITS.md section D:
  - D1: firm data is now real, but thin on green items;
  - D2: Green Score from 3 items, no `ge7b` / `ge8b`;
  - D3: the synthetic demo was dropped;
  - add: 2023 vs 2025 rounds, Rwanda's small sample (358 firms), Philippines is outside East Africa.

### #TODO Ramsey
- [ ] Add `GET /firms/matrix?level=country|cohort&country=` to `api.py`. It returns rows of `green_matrix_country.parquet` (and the cohort table if it exists). **There is no `level=firm`** on the deployed API: firm data is row-level. Agree the fields with Hà **before** coding. Draft in PLAN.md §5: `id, name, level, country, sector?, size_class?, n_firms, finance_gap, green_score, quadrant, share_priority, climate_risk, data_source`.
- [ ] Tests: `level=firm` returns 422; every row has `data_source = "es_microdata_aggregated"`; the `country=` filter works; cohort rows have `n_firms >= 20`.
- [ ] Deploy: **no ES `.dta` files** on Render or Streamlit Cloud. Only the committed artifacts are needed.
- [ ] Page 2: call Refilwe's `green_matrix.py` component. Show `data_source` under the chart. Headline: "Y% of Kenyan firms are a priority for green lending", with a country selector.
- [ ] Drop any "Synthetic sample" banner or B-3 work. Step 16 is cancelled.
- [ ] Slides and video: use Y% from `green_matrix_country.parquet` / `green_checks.json` only, never from the per-firm local view.
