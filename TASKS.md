# Tasks and deadlines

Team: **Hà** (model and service), **Ramsey** (API, UI, deploy, slides, video), **Refilwe** (green matrix, Country Lens, docs).
Steps refer to [BUILD_STEPS.md](BUILD_STEPS.md). Times are UTC, with Japan time (Hà, UTC+9) alongside. Rows are in deadline order.

**Deadline moved: submission is due 30/11 23:00 UTC+1 = 22:00 UTC (01/12 07:00 Japan time).** The old 10:59 UTC deadline and 04:00 UTC code freeze no longer apply; the new plan is below.

**Status as of 30/11 10:45 UTC:** ✅ done · 🟡 in progress · ☐ not started · ❌ cancelled.
- **Repo moved (30/11):** now `240-greenlend/10alytics-greenlend` (organization). Old URLs redirect. Ramsey is a repo **admin**; Refilwe keeps write. Update your local remote: `git remote set-url origin https://github.com/240-greenlend/10alytics-greenlend.git`.
- **Coding is done.** `main` = PRs #1, #3–#7, #9–#20. 301 tests pass, `make verify` OK, `scripts/smoke_demo.py` DEMO FLOW OK. After the freeze: bug fixes only.
- **Live API:** https://greenlend-api.onrender.com is `ok` but **behind `main`**: no `model_versions.global`, no `llm` block, `/economies` 404. Render and Streamlit Cloud deploy from **Ramsey's fork**, because they couldn't read the repo while it was private. The repo is public now. **Next:** Ramsey clicks "Sync fork", redeploys Render, reboots Streamlit.
- **Live UI:** https://10alytics-greenlend-1.streamlit.app is **public**. It is behind `main` until the fork is synced.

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
| ✅ | 18 | README (draft) + LIMITS refresh + MODEL_CARD draft | Hà | 29/11 22:00 | 30/11 07:00 | PR #12, PR #20 (MODEL_CARD, `/economies` `data_source`, smoke_demo fix, old Country Lens paths). Numbers checked against the artifacts |
| ✅ | — | `docs/SUBMISSION.md` + review fixes (commit `24eb6f9`) | Hà | 30/11 11:00 | 30/11 20:00 | Cherry-picked into PR #18 (README conflict resolved: both bullets kept) |
| ✅ | — | MANUAL_TEST (Steps 10–17), TRAINING (A-Global, other jobs), LIMITS fixes | Hà | 30/11 11:00 | 30/11 20:00 | In PR #18, separate commit. LIMITS C3 / E3 updated for PR #19 on 30/11 10:45 |
| ✅ | 9 | `GET /decisions?officer=` (decision history, newest first, no profile data) | Ramsey | 30/11 12:30 | 30/11 21:30 | PR #17. Contract §4.7. Public in the demo (LIMITS E3) |
| ✅ | 10 | **UI fixes:** sign-in kept across a refresh (`?officer=`), history loaded from `GET /decisions` at sign-in, optional customer reference (`custom-<ref>`, generated e.g. `KE-482913` when none is typed; at least one digit, so no plain names) | Ramsey | 30/11 12:30 | 30/11 21:30 | PR #19 |
| 🟡 | 17 | LLM layer live on Render | Hà → Ramsey | 30/11 12:30 | 30/11 21:30 | Code + 15 reviewed rewrites merged (PR #18). Left: Hà sends the key privately → Ramsey, after the fork sync, sets `ANTHROPIC_API_KEY` (secret) and `LLM_ENABLED=true` → `/health → llm.enabled true, prebuilt 15`, and Wanjiru's text is labelled "AI-written". **If not done by 13:00, keep `LLM_ENABLED=false`** (the template is the default) |
| ❄️ | — | **Code freeze**: bug fixes only after this point | Everyone | **30/11 13:00** | 30/11 22:00 | |
| 🟡 | 11b | Sync the fork, redeploy API + UI, phone test over mobile data | Ramsey | 30/11 15:00 | 01/12 00:00 | ⛳ Must-have: the UI is public. Left: "Sync fork" → redeploy Render → reboot Streamlit → `/health` shows `model_versions.global` and `llm`; `/economies` 140 rows; refresh keeps you signed in; history comes back → phone test (MANUAL_TEST Steps 10, 11, 13, 17) |
| ☐ | 19 | Slides + 2–3 minute video recorded on the deployed app | Ramsey | 30/11 18:00 | 01/12 03:00 | **No redeploy after recording.** Numbers only from the artifacts |
| ☐ | 18 | README + SUBMISSION + LIMITS final; MODEL_CARD (Hà re-checks the numbers) | Refilwe + Hà | 30/11 20:00 | 01/12 05:00 | Left: video and slides links; flip "off in the demo" in README §2 and SUBMISSION §2 once the LLM is on in Render; Refilwe reads MODEL_CARD. (Old Country Lens paths fixed.) |
| ☐ | 20 | Submit + test on another device + screenshot the confirmation | Hà | 30/11 21:00 | 01/12 06:00 | |
| 🚨 | — | **Organisers' final deadline** (23:00 UTC+1) | — | **30/11 22:00** | 01/12 07:00 | 1 h buffer after submission |

## Hand-offs to watch

- **Ramsey, now:** "Sync fork" → redeploy Render → reboot Streamlit → LLM env on Render → check the live app → phone test.
- **Hà, now:** send the Anthropic key to Ramsey privately (password manager or let him paste it into Render; never in chat or git).
- **Ramsey → Hà:** once `/health → llm.enabled` is `true`, Hà changes "off in the demo" to "on" in README §2 and SUBMISSION §2. If the LLM stays off, keep the text.
- **Everyone at 13:00:** code freeze. From then on: deploy, video, docs, submission.
- **After the video is recorded:** no redeploys. A redeploy wipes `decisions.sqlite` on Render (the decision history).
- **Until Render and Streamlit point at `240-greenlend/10alytics-greenlend`:** sync the fork after every merge, or the live app falls behind.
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

### #TODO Refilwe
- [ ] Review MODEL_CARD.md (draft by Hà, numbers from the artifacts) by 20:00 UTC: wording, anything missing.

### #TODO Ramsey
- [x] Make the Streamlit Cloud app public (30/11).
- [x] PR #17: `GET /decisions?officer=` + contract §4.7.
- [x] PR #19: sign-in kept across a refresh, history at sign-in, customer reference.
- [x] Fairness table and green matrix on Portfolio (PRs #11, #14); Country Lens in the nav (PR #15).
- [ ] "Sync fork" with `240-greenlend/10alytics-greenlend` `main`, redeploy Render, reboot Streamlit Cloud.
- [ ] On Render: `ANTHROPIC_API_KEY` as a **secret** and `LLM_ENABLED=true` (the other LLM vars are in `render.yaml`).
- [ ] Check the live app:
  - `/health` shows `model_versions.global` and `llm.enabled true, prebuilt 15`;
  - `/economies` returns 140 rows;
  - Wanjiru's text is labelled "AI-written";
  - a refresh keeps you signed in, and your history comes back.

  If the LLM looks wrong, set `LLM_ENABLED=false`: no code change is needed.
- [ ] Phone test over mobile data (⛳): MANUAL_TEST Steps 10, 11, 13, 17.
- [ ] Deploy: **no ES `.dta` files** on Render or Streamlit Cloud. Only the committed artifacts are needed.
- [ ] Slides and video by 18:00 UTC. Use Y% from `green_matrix_country.parquet` / `green_checks.json` only, never the per-firm local view. **No redeploy after recording.** Send the links to Hà for the README and SUBMISSION.
- [ ] Later (optional): point Render and Streamlit at `240-greenlend/10alytics-greenlend` (repo is public) and drop the fork. Streamlit needs the same subdomain and the `API_URL` secret again.
- [x] ❌ Dropped: `GET /firms/matrix?country=`. The UI reads the committed `green_matrix_country.parquet` through the component, so the demo doesn't need it.
- [x] ❌ Dropped: "Synthetic sample" banner / B-3 work (Step 16 cancelled).
