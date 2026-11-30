# Tasks and deadlines

Team: **Hà** (model and service), **Ramsey** (API, UI, deploy, slides, video), **Refilwe** (green matrix, Country Lens, docs).
Steps refer to [BUILD_STEPS.md](BUILD_STEPS.md). Times are UTC, with Japan time (Hà, UTC+9) alongside. Rows are in deadline order.

**Deadline moved: submission is due 30/11 23:00 UTC+1 = 22:00 UTC (01/12 07:00 Japan time).** The old 10:59 UTC deadline and 04:00 UTC code freeze no longer apply; the new plan is below.

**Status as of 30/11 10:00 UTC:** ✅ done · 🟡 in progress · ☐ not started · ❌ cancelled.
- **On `main`:** Steps 5–10, 11a, 12, 13 (all 5 items), 14, 15 (PRs #1, #3–#7, #9–#16). 268 tests pass, `make verify` OK.
- **PR #18 (`step17/llm-layer`), ready to merge:** Step 17 + 15 reviewed LLM rewrites + `docs/SUBMISSION.md` + filled MANUAL_TEST / TRAINING / LIMITS + this TASKS. 296 tests pass, `make verify` OK.
- **PR #17 (Ramsey):** `GET /decisions?officer=`, open.
- **Live API:** https://greenlend-api.onrender.com/health is `ok`, but it **still runs the old build**: `model_versions` has `africa` only and `/economies` is 404. It needs a redeploy from `main`.
- **Live UI:** https://10alytics-greenlend-1.streamlit.app is **public** (checked 30/11: it loads without a Streamlit account).

| ✓ | Step | Task | Owner | Due (UTC) | Japan time (Hà) | Notes |
|---|---|---|---|---|---|---|
| ✅ | 6 | OOF scores, `bankable_bar`, X%, cohort table | Hà | 28/11 11:00 | 28/11 20:00 | Merged. X% = 7.0% (per-country bar), 81 cohorts |
| ✅ | 7 | SHAP + explanation templates + `docs/api_contract.md` | Hà | 28/11 14:00 | 28/11 23:00 | Merged (PR #5) |
| ✅ | 8 | Artifacts, manifest, pinned versions, data-policy test | Hà | 28/11 15:00 | 29/11 00:00 | Merged (PR #5) |
| ✅ | — | ES microdata check: codebook, PLAN/BUILD_STEPS update, TODOs | Hà | 29/11 04:00 | 29/11 13:00 | Merged (PR #6) |
| ✅ | 9 | FastAPI + tests | Ramsey | 29/11 03:00 | 29/11 12:00 | Merged (PR #3) |
| ✅ | 11a | Deploy the API to Render; keep-awake ping | Ramsey | 29/11 06:00 | 29/11 15:00 | Merged (PR #4). `keep-awake.yml` pings `/health` every 10 min |
| ✅ | 12 | **B from ES microdata**: `etl_es.py`, `green.py`, Y%, sensitivity checks | Refilwe | 29/11 10:00 | 29/11 19:00 | Merged (PR #7). **Y% 23.2%**, 5 countries, 3,300 firms, max 1.9% switch under ±20% |
| ✅ | 10 | Streamlit: Home, Score a Profile, Priority Portfolio | Ramsey | 29/11 12:00 | 29/11 21:00 | Merged (PR #11, polish PR #13) |
| ✅ | 13 | A-Global on Findex (items 1–5) | Hà | 29/11 14:00 | 29/11 23:00 | Items 1–4 PR #9; item 5 PR #16: `/score` and `/explain` with `model: "global"`, bar per economy, `GET /economies`, contract v1.1 §3.1. **Live only after the Render redeploy** |
| ✅ | 15 | Country Lens: data, clustering, page in the app | Refilwe + Ramsey | 29/11 16:00 | 30/11 01:00 | PR #10 (code) + PR #15 (`app_pages/country_lens.py`, in the nav). k = 4, where next = Tanzania, Rwanda placed from 2017 data |
| ✅ | 14 | Green matrix + fairness table in the UI | Refilwe + Ramsey | 29/11 20:00 | 30/11 05:00 | PR #10 (component) + PR #11 (fairness table) + PR #14 (green matrix on Portfolio) |
| ✅ | 18 | README (draft) + LIMITS refresh | Hà | 29/11 22:00 | 30/11 07:00 | PR #12 merged. MODEL_CARD not written yet |
| ✅ | — | `docs/SUBMISSION.md` + review fixes (commit `24eb6f9`) | Hà | 30/11 11:00 | 30/11 20:00 | Cherry-picked into PR #18 (README conflict resolved: both bullets kept) |
| ✅ | — | MANUAL_TEST (Steps 10–17), TRAINING (A-Global, other jobs), LIMITS fixes | Hà | 30/11 11:00 | 30/11 20:00 | In PR #18, separate commit |
| ☐ | 10 | **UI fixes:** sign-in survives a refresh (`st.query_params`); optional customer reference for custom profiles (`custom-KE-0042`, `^[A-Za-z0-9-]{1,20}$`, no names) | Ramsey | 30/11 12:30 | 30/11 21:30 | No API change. Optional and last: `GET /decisions?officer=` to reload history (Render disk is temporary; add a LIMITS line) |
| 🟡 | 17 | LLM layer: merge, then key on Render | Hà → Ramsey | 30/11 12:30 | 30/11 21:30 | Code + **15 reviewed rewrites** (`artifacts/llm/rewrites.json`; 3 regenerated, 1 trimmed by hand) in **PR #18**. Left: Hà merges PR #18 → Ramsey sets `ANTHROPIC_API_KEY` (secret; Hà shares the key privately, never in chat or git) and `LLM_ENABLED=true` on Render → checks `/health → llm.enabled true, prebuilt 15`. **If not done by 12:30, keep `LLM_ENABLED=false`** (the template is the default) |
| ❄️ | — | **Code freeze**: bug fixes only after this point | Everyone | **30/11 13:00** | 30/11 22:00 | |
| 🟡 | 11b | Redeploy API + UI from `main`; phone test over mobile data | Ramsey | 30/11 15:00 | 01/12 00:00 | ⛳ Must-have: the UI is public; left are the redeploy and the phone test. Check `/health` shows `model_versions.global` (and `llm` if Step 17 is in); `/economies` returns 140 rows |
| ☐ | 19 | Slides + 2–3 minute video recorded on the deployed app | Ramsey | 30/11 18:00 | 01/12 03:00 | **No redeploy after recording.** Numbers only from the artifacts |
| ☐ | 18 | README + SUBMISSION + LIMITS final; MODEL_CARD (Hà re-checks the numbers) | Refilwe + Hà | 30/11 20:00 | 01/12 05:00 | Apply `docs/drafts/POST_MERGE_UPDATES.md`, then delete it. Add video and slides links. Fix old `pages/3_Country_Lens.py` paths in BUILD_STEPS and PLAN |
| ☐ | 20 | Submit + test on another device + screenshot the confirmation | Hà | 30/11 21:00 | 01/12 06:00 | |
| 🚨 | — | **Organisers' final deadline** (23:00 UTC+1) | — | **30/11 22:00** | 01/12 07:00 | 1 h buffer after submission |

## Hand-offs to watch

- **Ramsey, now:** the two UI fixes by 12:30, then the redeploy and the phone test. (The app is public ✅.)
- **Hà, now:** merge PR #18; share the Anthropic key with Ramsey privately (password manager or Render dashboard invite, not chat).
- **Ramsey, after PR #18:** Render env `ANTHROPIC_API_KEY` (secret) + `LLM_ENABLED=true`, redeploy, check `/health → llm`. Then tell Hà, who flips "off in the demo" to "on" in README §2 and SUBMISSION §2 (`docs/drafts/POST_MERGE_UPDATES.md` B4).
- **Everyone at 13:00:** code freeze. From then on: deploy, video, docs, submission.
- **After the video is recorded:** no redeploys. A redeploy wipes `decisions.sqlite` on Render.
- **Japan time:** Hà's slots from 15:00 UTC are at night (00:00–06:00 JST). If needed, Refilwe takes the final docs check and Ramsey submits.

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
- [x] **Step 13 item 5, merged (PR #16):** `/score` and `/explain` with `model: "global"` + Findex fields, bar per economy, `GET /economies`, contract v1.1 (§3.1, additive only). Updated with main on 30/11 (after PRs #12–#15): 268 tests pass, `make verify` OK. README §3 and §7 now mention `model: "global"` and `/economies`.
  - [x] Merged; Model A Africa requests are unchanged, so no UI change is needed.
  - [ ] After the Render redeploy: `/health` shows `model_versions.global`, and `/economies` returns 140 rows (at 09:40 UTC still the old build).
- [x] Step 17: merge main into `step17/llm-layer` and resolve the conflicts (service, Makefile, README, TASKS); README §5–§6.
- [x] Step 17: `make llm-cache` → 15 rewrites, each reviewed (3 regenerated, 1 trimmed), committed. PR #18.
- [x] `docs/SUBMISSION.md` into PR #18; SUBMISSION §6–§7 mention `model: "global"` and `/economies`; 296 tests.
- [x] MANUAL_TEST, TRAINING, LIMITS filled (PR #18).
- [ ] Merge PR #18; share the key with Ramsey privately.
- [ ] After Ramsey's Render check: flip "off in the demo" in README §2 and SUBMISSION §2; then delete `docs/drafts/POST_MERGE_UPDATES.md`.

### #TODO Refilwe
- [ ] MODEL_CARD.md (Step 18) by 20:00 UTC: data, model, metrics, fairness table, limits. Copy numbers from README §3 and LIMITS, don't recompute.

### #TODO Ramsey
- [ ] ❌ Dropped unless there is spare time before the freeze: `GET /firms/matrix?country=` in `api.py`. The UI reads the committed `green_matrix_country.parquet` through the component, so the demo doesn't need it. It returns the rows of `green_matrix_country.parquet`, and there is **no firm-level endpoint**. Fields (final, PLAN.md §5): `country, iso3, survey_year, n_firms, finance_gap, green_score, quadrant, share_priority_firms, share_conditions_firms, share_partners_firms, share_monitor_firms, data_source`.
- [ ] Tests: every row has `data_source = "es_microdata"`; the `country=` filter works; `n_firms >= 20` on every row; shares are in [0, 1].
- [ ] Deploy: **no ES `.dta` files** on Render or Streamlit Cloud. Only the committed artifacts are needed.
- [x] Make the Streamlit Cloud app public (30/11).
- [ ] Test on a phone over mobile data (⛳). Both URLs are already in the README.
- [ ] By 12:30 UTC: sign-in survives a refresh (`st.query_params`); optional customer reference for custom profiles, sent as `subject_id = "custom-KE-0042"` (pattern `^[A-Za-z0-9-]{1,20}$`, help text "Not the customer's name"), shown in the decision history; tests for valid, invalid and empty.
- [ ] Optional, only if everything above is done by 12:30: `GET /decisions?officer=&limit=` to reload history at sign-in, with tests and a contract update.
- [ ] After PR #18 is merged: on Render set `ANTHROPIC_API_KEY` as a **secret** and `LLM_ENABLED=true` (the other LLM vars are in `render.yaml`). Check `/health → llm.enabled true` and `llm.prebuilt 15`, then pick Wanjiru in the app: the text is labelled "AI-written". If anything looks wrong, set `LLM_ENABLED=false`: the template comes back with no redeploy of code.
- [ ] PR #17 (`GET /decisions?officer=`): rebase on main after PR #18, and add a LIMITS E3 line (the history is public by officer name and is wiped by a redeploy).
- [ ] Redeploy Render and Streamlit Cloud from `main` after the freeze, before recording.
- [ ] Drop any "Synthetic sample" banner or B-3 work. Step 16 is cancelled.
- [ ] Slides and video: use Y% from `green_matrix_country.parquet` / `green_checks.json` only, never from the per-firm local view.
