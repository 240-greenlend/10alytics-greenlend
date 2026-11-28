# Tasks and deadlines

Team: **Hà** (model and service), **Ramsey** (API, UI, deploy, slides, video), **Refilwe** (green matrix, Country Lens, docs).
Steps refer to [BUILD_STEPS.md](BUILD_STEPS.md). Times are UTC, with Japan time (Hà, UTC+9) alongside. Rows are in deadline order.

| ✓ | Step | Task | Owner | Due (UTC) | Japan time (Hà) | Notes |
|---|---|---|---|---|---|---|
| ✅ | 6 | OOF scores, `bankable_bar`, X%, cohort table | Hà | 28/11 11:00 | 28/11 20:00 | Include `api_contract.md` and the functions `score()`, `explain()`, `load_cohorts()` |
| ☐ | 7 | SHAP + explanation templates + `docs/api_contract.md` | Hà | 28/11 14:00 | 28/11 23:00 | |
| ☐ | 8 | Artifacts, manifest, pinned versions, data-policy test | Hà | 28/11 15:00 | 29/11 00:00 | |
| ☐ | 9 | FastAPI + tests | Ramsey | 29/11 03:00 | 29/11 12:00 | Start as soon as Hà finishes Step 8. The API is only a thin wrapper around Hà's functions |
| ☐ | 11a | Deploy the API to Render; set up a ping to keep it awake | Ramsey | 29/11 06:00 | 29/11 15:00 | ⛳ Must-have milestone. Set `LLM_ENABLED` and the API key on Render |
| ☐ | 12 | B-2: Enterprise Surveys indicators, `green.py`, Y%, sensitivity checks | Refilwe | 29/11 10:00 | 29/11 19:00 | Lock the green matrix column list by 06:00 UTC |
| ☐ | 10 | Streamlit: Home, Score a Profile, Priority Portfolio (build from the contract / local mode first) | Ramsey | 29/11 12:00 | 29/11 21:00 | |
| ☐ | 11b | Deploy the UI to Streamlit Cloud; test on a phone | Ramsey | 29/11 14:00 | 29/11 23:00 | ⛳ Must-have milestone. Set `LLM_ENABLED` and the API key on Render |
| ⛳ | — | **Must-have milestone** (latest cut-rule point: 29/11 17:00 UTC) | Everyone | 29/11 14:00 | 29/11 23:00 | |
| ☐ | 13 | A-Global on Findex, **only if ⛳ is met on time** | Hà | 29/11 14:00, drop if late | 29/11 23:00 | |
| ☐ | — | Backup demo video recorded on the deployed app | Ramsey | 29/11 16:00 | 30/11 01:00 | |
| ☐ | 15 | Country Lens: data, clustering, map page | Refilwe | 29/11 16:00 | 30/11 01:00 | |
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

- **Hà → Ramsey:** Step 8 done (28/11 15:00) unblocks Step 9. Step 10 can start earlier from `api_contract.md` in local mode.
- **Refilwe → Ramsey:** green matrix columns locked by 29/11 06:00; `green_matrix.py` component ready by 29/11 20:00.
- **⛳ at 29/11 14:00:** if it slips, Step 13 (A-Global) is dropped. Nothing is added after the cut-rule point (17:00 UTC).
