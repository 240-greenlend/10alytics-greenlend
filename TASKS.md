# Tasks and deadlines

Team: **Hà** (model and service), **Ramsey** (API, UI, deploy, slides, video), **Refilwe** (green matrix, Country Lens, docs).
Steps refer to [BUILD_STEPS.md](BUILD_STEPS.md). Times are UTC, with Japan time (Hà, UTC+9) alongside. Rows are in deadline order.

**Status as of 29/11 16:00 UTC:** ✅ done · 🟡 in progress · ☐ not started · ❌ cancelled.
- **Live API:** https://greenlend-api.onrender.com/health returns `ok`, `stubs: []`, model `africa-2026-11-29-9339330`.
- **Live UI:** https://10alytics-greenlend-1.streamlit.app is deployed but **still private**: it redirects to a Streamlit sign-in, so judges can't open it yet.
- **On `main`:** Steps 5–10, 11a, 12, 13 (items 1–4), 14–15 code (PRs #1, #3–#7, #9–#11). 235 tests pass.
- **Not on `main` yet:** Step 17 (`step17/llm-layer`, no PR).

| ✓ | Step | Task | Owner | Due (UTC) | Japan time (Hà) | Notes |
|---|---|---|---|---|---|---|
| ✅ | 6 | OOF scores, `bankable_bar`, X%, cohort table | Hà | 28/11 11:00 | 28/11 20:00 | Merged. X% = 7.0% (per-country bar), 81 cohorts |
| ✅ | 7 | SHAP + explanation templates + `docs/api_contract.md` | Hà | 28/11 14:00 | 28/11 23:00 | Merged (PR #5). `explain()` is real (`source: "template"`) |
| ✅ | 8 | Artifacts, manifest, pinned versions, data-policy test | Hà | 28/11 15:00 | 29/11 00:00 | Merged (PR #5) |
| ✅ | — | ES microdata check: codebook, PLAN/BUILD_STEPS update, TODOs | Hà | 29/11 04:00 | 29/11 13:00 | Merged (PR #6) |
| ✅ | 9 | FastAPI + tests | Ramsey | 29/11 03:00 | 29/11 12:00 | Merged (PR #3, 28/11). `api.py` + `tests/test_api.py`; gender blocked with `extra="forbid"` |
| ✅ | 11a | Deploy the API to Render; set up a ping to keep it awake | Ramsey | 29/11 06:00 | 29/11 15:00 | Merged (PR #4). Live at `greenlend-api.onrender.com`. `keep-awake.yml` pings `/health` every 10 min (last runs green). `LLM_ENABLED` and the API key are still to set (Step 17) |
| ✅ | 12 | **B from ES microdata**: `etl_es.py`, `green.py`, Y%, sensitivity checks | Refilwe | 29/11 10:00 | 29/11 19:00 | Branch `step12/green-matrix`, PR #7. Green Score includes electricity intensity. **Y% 23.2%**, 5 African countries, 3,300 firms, max 1.9% switch under ±20% |
| ✅ | 10 | Streamlit: Home, Score a Profile, Priority Portfolio (build from the contract / local mode first) | Ramsey | 29/11 12:00 | 29/11 21:00 | Merged (PR #11, 13:52). Home (quick score, top groups, decisions), Score, Portfolio; API first with local fallback; sign-in; account menu. Score card shows one decimal when score and bar round equal. Portfolio uses `render_fairness_table()` |
| 🟡 | 11b | Deploy the UI to Streamlit Cloud; test on a phone | Ramsey | 29/11 14:00 | 29/11 23:00 | ⛳ Must-have milestone. Deployed at `10alytics-greenlend-1.streamlit.app`, but **private** (sign-in redirect). Left: make it public (Settings → Sharing), phone test over mobile data, both URLs in README. `LLM_ENABLED` and the API key on Render wait for Step 17 |
| 🟡 | — | **Must-have milestone** (latest cut-rule point: 29/11 17:00 UTC) | Everyone | 29/11 14:00 | 29/11 23:00 | **Missed 14:00.** API live and UI merged and deployed; not met until the UI is public and the phone test passes |
| 🟡 | 13 | A-Global on Findex, **only if ⛳ is met on time** | Hà | 29/11 14:00, drop if late | 29/11 23:00 | Items 1–4 merged (PR #9): ETL, weighted LightGBM (ROC-AUC 0.877, 140 economies), region and Kenya metrics, `docs/kenya_driver_comparison.png`. **Item 5 (`model: "global"` in `/score`) on hold**: ⛳ missed 14:00, so by the cut rule it is dropped unless ⛳ is met and item 5 ships by 17:00. The UI and slides don't need it |
| ☐ | — | Backup demo video recorded on the deployed app | Ramsey | 29/11 16:00 | 30/11 01:00 | |
| 🟡 | 15 | Country Lens: data, clustering, map page | Refilwe | 29/11 16:00 | 30/11 01:00 | Code merged (PR #10). 35 SSA countries, k = 4, where next = Tanzania. Rwanda (Findex 2017) is placed, not fitted. ES tab = 5 countries. **Not visible in the app:** `pages/3_Country_Lens.py` is not in `PAGES` in `app/Home.py` (Ramsey) |
| 🟡 | 14 | Green matrix + fairness table in the UI | Refilwe | 29/11 20:00 | 30/11 05:00 | Code merged (PR #10). Fairness table is live on Portfolio (PR #11). **Left:** Portfolio does not call `render_green_matrix()` yet (Ramsey). Refilwe to review Hà's fixes |
| 🟡 | 17 | LLM layer: 3 s timeout, fall back to the template, label "AI-written" | Hà | 29/11 20:00 | 30/11 05:00 | Code done on `step17/llm-layer` (3 commits, no PR yet): `llm.py`, guardrail, pre-built reviewed rewrites (`make llm-cache`). Off by default. Blocked: Anthropic account has no credit, so `artifacts/llm/rewrites.json` is not built yet |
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
- ~~**Hà → Refilwe:** merge `data/enterprise-surveys` and send the `es-*.dta` files.~~ ✅ Done (PR #6); Step 12 merged.
- **Ramsey, now (⛳ is late):** make the Streamlit app public, run the phone test, put both URLs in the README. Then add Country Lens to `PAGES` and call `render_green_matrix()` on Portfolio. Delete the old `step10/streamlit-integrations` branch.
- ~~**Refilwe → Ramsey:** `green_matrix.py` component ready by 29/11 20:00.~~ ✅ Merged (PR #10).
- **⛳ missed 14:00:** Step 13 item 5 is dropped unless ⛳ is met and it ships by 17:00 UTC. Nothing is added after the cut-rule point.
- **Hà:** open a PR for `step17/llm-layer`; top up Anthropic credit, run `make llm-cache`, review and `--approve` the rewrites.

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
  - **29/11 16:00:** on hold. ⛳ missed 14:00 (UI still private), and about 1 h is left before the 17:00 cut, so it is dropped unless ⛳ is met first.

### #TODO Refilwe
- [x] Pull branch `data/enterprise-surveys`. Get the six `es-*.dta` files from Hà (they are not in git) into `dataset/`, then run `make check-data` (all must be `OK`).
- [x] Read [docs/es_codebook.md](docs/es_codebook.md), especially §3 (two layouts) and §4 (negative codes = NA).
- [x] Column list of `green_matrix_country.parquet` locked (BUILD_STEPS 12.5): `country, iso3, survey_year, n_firms, finance_gap, green_score, quadrant, share_priority_firms, share_conditions_firms, share_partners_firms, share_monitor_firms, data_source`.
- [x] `src/greenlend/etl_es.py`: 2023 and 2025 layouts mapped → `data/processed/es_firms.parquet` (local); `make green`; `tests/test_etl_es.py`.
- [x] `src/greenlend/green.py`: Finance Gap (4 items), Green Score (`ge7` 0.35, `ge8d` 0.35, electricity intensity 0.30), pooled weighted median (each country weighted equally), strictly above = high. No `climate_risk` flag (team decision).
- [x] Electricity intensity added (`n2b` in 2023, `c32b` × 12 in 2025, ÷ `d2`): coverage 85–99% per country.
- [x] Checks → `artifacts/green_checks.json`: PC1 (agrees with the weights), ±20% sensitivity (max 1.9%), equal-weight Y% (21.3%), Y% by size, `gs_elec` coverage.
- [x] **Y%** = 23.2% pooled; per country Tanzania 45.1% · Uganda 25.7% · Kenya 17.3% · Ghana 15.0% · Rwanda 13.6%.
- [x] `artifacts/green_matrix_country.parquet` (`data_source = "es_microdata"`) passes `check_table`; registered in the manifest; `make test` green.
- [x] Decided: country table only, no cohort table.
- [x] `app/components/green_matrix.py` (Step 14): country points, selector, stacked shares, fairness table. Firm points (local or video only) not done; optional.
- [x] `countries.py` + `pages/3_Country_Lens.py` (Step 15). Rwanda placed from Findex 2017.
- [ ] Review Hà's fixes on `step14-15/green-ui-country-lens`: caption read from `green_items_used`, country selector, Rwanda fallback.
- [x] LIMITS.md section D (Hà, 30/11, on `docs/readme`; Refilwe to re-read):
  - D1: firm data is now real, but thin on green items;
  - D2: Green Score from 3 items, no `ge7b` / `ge8b`;
  - D3: the synthetic demo was dropped;
  - add: 2023 vs 2025 rounds, Rwanda's small sample (358 firms), Philippines is outside East Africa.

### #TODO Ramsey
- [ ] Add `GET /firms/matrix?country=` to `api.py`. It returns the rows of `green_matrix_country.parquet`, and there is **no firm-level endpoint**. Fields (final, PLAN.md §5): `country, iso3, survey_year, n_firms, finance_gap, green_score, quadrant, share_priority_firms, share_conditions_firms, share_partners_firms, share_monitor_firms, data_source`.
- [ ] Tests: every row has `data_source = "es_microdata"`; the `country=` filter works; `n_firms >= 20` on every row; shares are in [0, 1].
- [ ] Deploy: **no ES `.dta` files** on Render or Streamlit Cloud. Only the committed artifacts are needed.
- [ ] Add `app/pages/3_Country_Lens.py` to `PAGES` in `app/Home.py`. `st.navigation` turns off the auto `pages/` folder, so the page won't show otherwise. Or move it to `app_pages/country_lens.py`.
- [x] Use `render_fairness_table()` in place of the inline fairness table (PR #11).
- [ ] Page 2: call `render_green_matrix()` from Refilwe's `green_matrix.py`. Show `data_source` under the chart. The component already has the per-country headline and selector.
- [ ] Make the Streamlit Cloud app public, test on a phone over mobile data, and add both URLs to the README (⛳).
- [ ] Drop any "Synthetic sample" banner or B-3 work. Step 16 is cancelled.
- [ ] Slides and video: use Y% from `green_matrix_country.parquet` / `green_checks.json` only, never from the per-firm local view.
