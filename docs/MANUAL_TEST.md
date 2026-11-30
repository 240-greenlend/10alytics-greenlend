# Manual test guide: Steps 1–17

Use this to check each step by hand on your own laptop: after a merge, before the demo, or when something looks wrong. Every section lists the commands to run, what you should see, and a checklist.

- Steps refer to [BUILD_STEPS.md](../BUILD_STEPS.md).
- Expected numbers come from the reference run (seed 42, pinned versions in `requirements.txt`). Small differences (±0.005) are fine. Large ones mean different data or library versions: run `make check-data` and `pip install -r requirements.txt`.
- Run everything from the repo root, with the venv active.

```bash
cd 10alytics-greenlend
source .venv/bin/activate
```

**Quick full check** (about 2 minutes):

```bash
make check-data && pytest -q && python scripts/smoke_demo.py
```

All three must pass before a demo. The per-step checks below tell you *where* something broke.

---

## Step 1 — Environment

```bash
python --version                                   # Python 3.12.x
python -c "import lightgbm, sklearn, shap, pandas; print(lightgbm.__version__, sklearn.__version__, shap.__version__, pandas.__version__)"
pip check
```

| Check | Expected |
|---|---|
| Python | 3.12.x (`.python-version`) |
| Versions | LightGBM 4.7.0 · scikit-learn 1.9.1 · SHAP 0.54.1 · pandas 3.1.1 |
| `pip check` | `No broken requirements found.` |

- [ ] Imports work. On macOS, `Library not loaded: libomp.dylib` means you need `brew install libomp`.
- [ ] `python -c "import greenlend"` works. If not, run `pip install -e .`.

## Step 2 — Shared schemas

```bash
pytest -q tests/test_schemas.py
python -c "from greenlend import schemas; print(schemas.MODEL_FEATURES); print('gender' in str(schemas.MODEL_FEATURES))"
```

- [ ] Tests pass.
- [ ] The 9 model features are printed, and the second line prints `False`: gender is never a model feature.
- [ ] Dataset typos are kept on purpose: `"Divorced/Seperated"` and `"Dont know"` appear in `schemas.MARITAL`.

## Step 3 — Raw data and Zindi ETL

```bash
make check-data          # every file → OK
make etl                 # → data/processed/zindi_clean.parquet
python -c "import pandas as pd; d=pd.read_parquet('data/processed/zindi_clean.parquet'); print(d.shape, d.bank_account.mean().round(3), d.profile_id.is_unique)"
git check-ignore -v dataset/ data/processed/zindi_clean.parquet
```

| Check | Expected |
|---|---|
| `check-data` | `12/12 files OK` (Zindi, Findex, IMF FAS, 6 ES files) |
| Clean table | `(23524, 13)`, base rate `0.141`, `True` |
| `check-ignore` | both paths ignored (one `.gitignore` rule printed per path) |

- [ ] A `MISMATCH` means your raw file differs from the team's. Re-download it (README → "Get the data").
- [ ] `git status` never shows anything under `dataset/` or `data/processed/`.

## Step 4 — EDA notebook

```bash
jupyter nbconvert --to notebook --execute --inplace \
  --ExecutePreprocessor.kernel_name=greenlend notebooks/01_eda_zindi.ipynb
ls docs/eda_*.png
```

- [ ] The notebook runs end to end with the kernel **`greenlend (.venv)`**.
- [ ] Three charts exist in `docs/`: education, job, and country × location.
- [ ] Only aggregates are printed. No `uniqueid_` or `profile_id` values appear in any output: `grep -c uniqueid_ notebooks/01_eda_zindi.ipynb` → `0`.

## Step 5 — Model A Africa (training)

```bash
make train-quick         # smoke run, writes to /tmp only (~5 s)
make train               # full run → artifacts/ (~30 s)
make priority            # ALWAYS after make train (train rewrites metrics.json)
make inspect             # what is inside the .joblib
```

Expected console output of `make train`:

| Line | Expected |
|---|---|
| CV | logreg PR-AUC 0.565 · lgbm PR-AUC 0.577 |
| Winner | `lgbm`, bar policy `per_country`. Bars: Kenya 0.824 · Rwanda 0.604 · Tanzania 0.756 · Uganda 0.681 |
| Hold-out | PR-AUC 0.547 · ROC-AUC 0.846 · X% 7.0% (6.0% with one global bar) |
| Fairness, global → per-country bar | country gap 28.7 → 3.2 pts; gender 11.9 → 11.6 ⚠; location 29.4 → 27.4 ⚠ |
| LightGBM vs LogReg | better in 5/5 folds; hold-out PR-AUC +0.017, 95% CI [−0.002, +0.035] |
| Bar sensitivity | p25 26.6% · p50 7.0% · p75 1.3% |
| Bar check | `deployed model flags 6.0% … reference X% 7.0% (ok)` |

- [ ] `make inspect` shows the two hand-made profiles: Kenya urban trader ≈ 89, Uganda rural spouse ≈ 1.
- [ ] `pytest -q tests/test_train_a.py` passes.
- [ ] Gender is not a feature: `python -c "import json; print(json.load(open('artifacts/metrics.json'))['features'])"`.

## Step 6 — Out-of-fold scores, X%, priority cohorts

```bash
make priority
python - <<'EOF'
import json, pandas as pd
from greenlend.data_policy import check_table
m = json.load(open("artifacts/metrics.json"))["priority"]
print("X%:", round(m["x_pct_unbanked_look_bankable"], 3), {c: round(v["x_pct"], 3) for c, v in m["by_country"].items()})
print("sensitivity:", {q: round(v["x_pct"], 3) for q, v in m["x_pct_sensitivity"].items()})
c = pd.read_parquet("artifacts/priority_cohorts.parquet")
print(len(c), "cohorts · min n", c.n_unbanked.min(), "· policy", check_table(c, "cohorts"))
print("sorted by reach:", (c.share_look_bankable * c.n_unbanked).is_monotonic_decreasing)
EOF
git check-ignore -v artifacts/priority_list.parquet
```

| Check | Expected |
|---|---|
| X% | 0.07; Kenya 0.088 · Rwanda 0.10 · Tanzania 0.026 · Uganda 0.04 |
| Sensitivity | p25 0.257 · p50 0.07 · p75 0.014 |
| Cohorts | 81 cohorts · min n ≥ 20 · policy `[]` · sorted `True` |
| Per-person list | ignored by git (local only) |

- [ ] `share_look_bankable` and `avg_score` are shares in [0, 1], never percentages.
- [ ] `pytest -q tests/test_priority.py` passes.

## Step 7 — SHAP explanations and product rule

```bash
python - <<'EOF'
from greenlend.service import get_service
s = get_service()
for p in s.presets():
    r = s.explain(p["profile"])
    print(f'{p["name"]:<34} {r["inclusion_score"]*100:5.1f} {r["segment"]:<19} {r["suggested_product"]}')
tz = {**s.presets()[0]["profile"], "country": "Tanzania"}
print("TZ uses location?", "location_type" in [x["feature"] for x in s.explain(tz)["positives"] + s.explain(tz)["negatives"]])
print(s.explain(s.presets()[3]["profile"])["text"])
EOF
```

| Preset | Score | Segment | Product |
|---|---|---|---|
| Wanjiru, Nairobi trader | 88.8 | underserved_likely | Micro-loan (via mobile money) |
| Joseph, rural farmer | 20.5 | low | Agri input loan |
| Grace, student with a phone | 78.1 | low (Kenya bar 82.4) | Mobile-money wallet / savings |
| Daniel, informal worker | 24.7 | low | Mobile-money wallet / savings |
| Esther, salaried nurse | 96.7 | underserved_likely | Basic bank account + salary account |

- [ ] `TZ uses location? False`: urban/rural is never a reason for Tanzania.
- [ ] The text reads "Signals that raise the score: … Main barriers: …". It never contains "because", "probability" or "%".
- [ ] Country is never listed as a reason.
- [ ] `pytest -q tests/test_explain.py` passes. It includes the persona tests: the salaried nurse gets a salary account, a farmer with a phone gets an agri loan via mobile money.

## Step 8 — Artifacts, manifest, pinned versions

```bash
pytest -q tests/test_artifacts.py tests/test_data_policy.py
make verify              # rerun train + priority in a temp folder (~2 min)
python -c "from greenlend.service import get_service; h=get_service().health(); print(h['environment_ok'], h['stubs'], h['bar_policy'])"
du -sh artifacts/
```

| Check | Expected |
|---|---|
| Tests | pass |
| `make verify` | `OK` for `model_a_africa.joblib`, `priority_cohorts.parquet`, `metrics.json` |
| Health | `True [] per_country` |
| Size | a few MB (budget: 50 MB in total, 25 MB per file) |

- [ ] **Stale-artifact detection works.** Copy `artifacts/` to a temp folder, change one number in its `metrics.json`, then check that `python -c "from greenlend import artifacts; print(artifacts.verify('<temp folder>'))"` reports `metrics.json`. Never edit the real `artifacts/` by hand.
- [ ] `git ls-files artifacts` lists only allow-listed files (no `priority_list.parquet`, no `decisions.sqlite`).

## Step 9 — FastAPI

Terminal 1: `make api` (serves on http://127.0.0.1:8000; docs at http://127.0.0.1:8000/docs).

Terminal 2:

```bash
API=http://127.0.0.1:8000
P='{"country":"Kenya","location_type":"Urban","cellphone_access":"Yes","household_size":4,"age_of_respondent":34,"relationship_with_head":"Head of Household","marital_status":"Married/Living together","education_level":"Secondary education","job_type":"Self employed"}'

curl -s $API/health | python -m json.tool | head -20
curl -s -X POST $API/score   -H 'Content-Type: application/json' -d "$P"
curl -s -X POST $API/explain -H 'Content-Type: application/json' -d "$P" | python -m json.tool | head -30
curl -s "$API/cohorts?country=Kenya&limit=3" | python -m json.tool | head -30
curl -s $API/presets | python -c "import json,sys; print([p['id'] for p in json.load(sys.stdin)])"

# must be rejected with 422:
curl -s -o /dev/null -w "%{http_code}\n" -X POST $API/score -H 'Content-Type: application/json' -d "${P%\}},\"gender_of_respondent\":\"Female\"}"
curl -s -o /dev/null -w "%{http_code}\n" -X POST $API/score -H 'Content-Type: application/json' -d "${P/Self employed/Astronaut}"
curl -s -o /dev/null -w "%{http_code}\n" "$API/cohorts?country=Ghana"

curl -s -X POST $API/decisions -H 'Content-Type: application/json' \
  -d '{"subject_id":"preset-wanjiru","decision":"accept","model_version":"test"}'
```

| Request | Expected |
|---|---|
| `/health` | `status ok`, `stubs []`, `environment_ok true`, 4 per-country bars |
| `/score` (Wanjiru) | `inclusion_score 0.8877`, `segment underserved_likely`, `bankable_bar 0.8237`, `bar_policy per_country` |
| `/explain` | 3 positives, `source "template"`, product "Micro-loan (via mobile money)" |
| `/cohorts?country=Kenya` | only Kenya rows, `n_unbanked ≥ 20` |
| `/presets` | 5 ids, from `preset-wanjiru` to `preset-esther` |
| gender / Astronaut / Ghana | `422` · `422` · `422` |
| `/decisions` | `{"id": …, "saved_at": "…"}`; the row lands in `artifacts/decisions.sqlite` (gitignored) |

- [ ] `pytest -q tests/test_api.py` passes.
- [ ] Stopping the API (Ctrl-C) doesn't affect the service tests: the API is only a thin wrapper.

## Step 10 — Streamlit UI

```bash
make api                                   # terminal 1 (optional)
API_URL=http://127.0.0.1:8000 make ui      # terminal 2 → http://localhost:8501
```

Demo flow, with the API running:

- [ ] **Sign-in:** the app asks for a name first. After "Continue", the name sits in the account menu at the top right, and "Sign out" goes back to the sign-in form.
- [ ] **Navigation:** 4 pages: Home, Score, Portfolio, Countries. There is no Streamlit sidebar.
- [ ] **Home:** quick score, the top groups to approach, and "Your decisions today". "Open" on a group opens the Portfolio already filtered.
- [ ] **Score page:** choose the sample customer "Wanjiru". The customer card shows her story. The score card shows **"89 / 100"** with the caption "ranking score … not a probability", and no "%" next to the score.
- [ ] Positive and negative reasons appear in two columns, with the suggested product. Under the text: "AI-written" (LLM on, as in the demo) or "Template".
- [ ] Before deciding, the page says "Product is based on the main job; use Edit if the person has other income." 
- [ ] Accept, Edit and Reject work. Edit opens a prefilled text box. The decision appears in "Your decisions" and in the CSV download ("Download as CSV").
- [ ] **One decision per score:** after Accept, Edit or Reject, the three buttons are disabled and the page says "Decision saved: accept. Score again to decide on another person." Scoring again (or Quick score on Home) enables them.
- [ ] **Custom profile:** change a field of a sample (or fill the form), leave "Customer reference" empty, score, Accept: the page says "Saved as KE-…. GreenLend stores references, not names." A reference without a digit (e.g. "Jane Doe") is rejected.
- [ ] Refresh the page: you stay signed in (`?officer=` in the URL), and your decisions come back on Home.
- [ ] When score and bar round to the same number, both show one decimal (e.g. "81.6 / 100, bar 82.4"), never "82 below 82".
- [ ] **Portfolio page:** the country, location, phone and job filters work. The headline X% is visible. The table is sorted by reachable people. The caption says "Cohorts with fewer than 20 people are hidden".
- [ ] Clicking a cohort shows a live score and SHAP reasons for its `representative_profile`.
- [ ] The footer says **"Served by API"**.

Local mode:

- [ ] Stop the API (Ctrl-C in terminal 1), then reload the page. The UI keeps working, and the footer says **"Local mode"**. Start the API again and press "Retry API": the footer goes back to "Served by API".
- [ ] Without `API_URL` (`make ui` alone), the UI runs in local mode from the start.

Phone layout:

- [ ] In browser dev tools, set the width to 390 px: the bottom bar shows the 4 pages and highlights the active one, the account menu stays top right, and there is no horizontal scroll.
- [ ] `pytest -q tests/test_app.py` passes.

## Step 11 — Deploy

**11a, API on Render** (done):

```bash
curl -s --max-time 60 https://greenlend-api.onrender.com/health | python -m json.tool | head -40
gh run list --workflow keep-awake.yml --limit 3
```

- [ ] `status ok`. `model_versions.africa` matches `artifacts/metrics.json → model_version` on `main`, and `model_versions.global` matches `metrics_global.json → model_version`. If either doesn't match, Render hasn't redeployed yet.
- [ ] The first call after a long pause can take ~50 s (cold start). A second call is fast.
- [ ] The keep-awake runs are `completed success`, every ~10 minutes.
- [ ] `/score` with gender returns `422` on the live URL too (rerun the Step 9 curl with `API=https://greenlend-api.onrender.com`).

**11b, UI on Streamlit Cloud** (deployed, public since 30/11):

- [ ] https://10alytics-greenlend-1.streamlit.app opens in a private window **without a Streamlit account**.
- [ ] The secret `API_URL` is set to the Render URL; the footer says "Served by API".
- [ ] The full demo flow from Step 10 works on the **deployed** app.
- [ ] **Phone test** on a real phone (mobile data, not Wi-Fi): pages load, there is no horizontal scroll, and buttons can be tapped.
- [ ] Local mode on the cloud: suspend the Render service (or set a wrong `API_URL`). The app must still score with the "Local mode" footer, which proves `packages.txt` (`libgomp1`) works.
- [ ] No ES `.dta` file or `data/processed/` file is part of the deployment.

## Step 12 — Green matrix (Enterprise Surveys)

```bash
make check-data          # the 6 es-*.dta files → OK
make green
python - <<'EOF'
import json, pandas as pd
from greenlend.data_policy import check_table
t = pd.read_parquet("artifacts/green_matrix_country.parquet")
print(t[["country", "n_firms", "finance_gap", "green_score", "quadrant", "share_priority_firms"]].round(3).to_string(index=False))
print("policy:", check_table(t, "green"), "· data_source:", t.data_source.unique())
c = json.load(open("artifacts/green_checks.json"))
print("Y%", c["y_share"], "· equal weights", c["y_share_equal_weights"], "· max switch", c["sensitivity"]["max_share_switched"])
print("PC1", c["pc1_green"]["loadings"], c["pc1_green"]["agrees_with_weights"])
print("gs_elec coverage", c["gs_elec_coverage"])
EOF
git check-ignore -v data/processed/es_firms.parquet
```

| Check | Expected |
|---|---|
| Console | `Firms: 3300 (47 dropped …)` from Ghana, Kenya, Rwanda, Tanzania, Uganda |
| Y% | **0.232** · equal weights 0.213 · max switch 0.019 (< 0.10) |
| Per country (`share_priority_firms`) | Tanzania 0.451 · Uganda 0.257 · Kenya 0.173 · Ghana 0.150 · Rwanda 0.136 |
| PC1 | `gs_monitor` 0.70 · `gs_energy` 0.70 · `gs_elec` 0.15 · `True` |
| `gs_elec` coverage | 0.85 (Tanzania) to 0.99 (Rwanda) |
| Policy | `[]`, data_source `['es_microdata']` |
| Firm table | `es_firms.parquet` is ignored by git |

- [ ] `pytest -q tests/test_green.py tests/test_etl_es.py` passes. It covers both survey layouts (2023 `k82`/`n2b`, 2025 `k82a`/`k82b`/`c32b` × 12).
- [ ] `python -m greenlend.etl_es --all` also runs. It adds the Philippines and changes the pooled medians, so **don't** commit that output. Rerun `make green` afterwards.
- [ ] `pytest -q tests/test_artifacts.py` still passes: both green files are registered in `manifest.json → artifacts`.

## Step 13 — A-Global (Findex 2025)

```bash
make global              # Findex ETL + train (~40 s) → model_a_global.joblib, metrics_global.json, docs/kenya_driver_comparison.png
python -c "import json; m=json.load(open('artifacts/metrics_global.json')); print(m['n_rows'], m['winner'], round(m['holdout']['roc_auc'],3), round(m['holdout']['pr_auc'],3)); print({e: m['bankable_bar_by_economy'][e] for e in ['KEN','TZA','UGA']}, len(m['economies']))"
```

| Check | Expected |
|---|---|
| Rows | 144,090 rows, **140 economies**, winner `lgbm` |
| Hold-out | ROC-AUC **0.877**, PR-AUC 0.945 (weighted base rate 0.707) |
| Bars | KEN 0.8759 · TZA 0.4592 · UGA 0.6573 · 140 economies |
| Chart | `docs/kenya_driver_comparison.png`: Zindi phone 27% → Findex work 28%, education 24% |

Through the API (with `make api` running):

```bash
G='{"model":"global","economy":"KEN","location_type":"Rural","phone":"Yes","education":"Secondary","work":"In workforce","income":"Q2","age":34}'
curl -s -X POST $API/explain -H 'Content-Type: application/json' -d "$G" | python -m json.tool | head -12
curl -s $API/economies | python -c "import json,sys; r=json.load(sys.stdin); print(len(r), r[0])"
curl -s -o /dev/null -w "%{http_code}\n" -X POST $API/score -H 'Content-Type: application/json' -d "${G%\}},\"gender\":\"Female\"}"
curl -s -o /dev/null -w "%{http_code}\n" -X POST $API/score -H 'Content-Type: application/json' -d "${G/KEN/XXX}"
```

- [ ] `/explain`: `inclusion_score 0.9003`, `bankable_bar 0.8759`, `model "global"`, text "…bankable bar for Kenya (88)…", product "Micro-loan (via mobile money)".
- [ ] `/economies`: `140 {'economy': 'ALB', 'name': 'Albania', …}`.
- [ ] gender → `422`; unknown economy `XXX` → `422`. A Zindi profile with `"model": "global"` → `422`.
- [ ] Model A Africa requests are unchanged (rerun the Step 9 checks).
- [ ] `pytest -q tests/test_train_global.py tests/test_etl_findex.py tests/test_api.py tests/test_service.py` passes.

## Step 14 — Fairness table and green matrix in the UI

On the **Portfolio** page:

- [ ] "Fairness check" expander: the per-country bar closes the country gap (28.7 → 3.2 pts); gender (11.6) and location (27.4) are flagged ⚠.
- [ ] "Green lending by country" expander: the country selector defaults to **Kenya, 17%**; choosing Tanzania shows **45%**. The caption gives the pooled **23%** and `data_source: es_microdata`.
- [ ] The chart has one dot per country (no firm points) and a stacked bar of quadrant shares.
- [ ] `pytest -q tests/test_green_view.py tests/test_app.py` passes.

## Step 15 — Country Lens

```bash
make countries           # runs `make green` first → artifacts/country_clusters.{parquet,json}
python -c "import json; c=json.load(open('artifacts/country_clusters.json')); print(c['k'], c['silhouette'], c['n_countries_fit'], c['where_next'], c['assigned_from_older_data'])"
```

| Check | Expected |
|---|---|
| Clusters | `4 {'3': 0.287, '4': 0.299, '5': 0.298} 35` |
| Where next | `['Tanzania']` |
| Older data | `{'Rwanda': 2017}`: placed, not fitted |

- [ ] In the app, **Countries** is in the nav. The page shows the map, "What each market type means" and "Country detail".
- [ ] Rwanda's detail card has the "older data" note, and Rwanda is never "where next".
- [ ] Rerunning `make countries` gives the same files (`git status` clean).
- [ ] `pytest -q tests/test_countries.py` passes.

## Step 17 — LLM rewrite (optional; off by default, on in the demo)

```bash
pytest -q tests/test_llm.py
LLM_ENABLED=false python -c "from greenlend.service import get_service; from greenlend.presets import PRESETS; print(get_service().explain(PRESETS[0]['profile'])['source'])"
LLM_ENABLED=true  python -c "from greenlend.service import get_service; from greenlend.presets import PRESETS; s=get_service(); print([s.explain(p['profile'])['source'] for p in PRESETS], s.health()['llm'])"
make llm-cache ARGS="--dry-run"        # the 15 templates that would be sent (no call, no cost)
```

| Check | Expected |
|---|---|
| Off | `template` |
| On (pre-built rewrites, no live call) | `['llm', 'llm', 'llm', 'llm', 'llm']`, `prebuilt 15`, `stats {'prebuilt_hit': 5}` |
| Dry run | 5 presets + 10 groups |

- [ ] `artifacts/llm/rewrites.json`: 15 entries, all `"reviewed": true`. Read a few: each keeps the score and the product, adds no advice, and has no "%", "probability" or "because".
- [ ] With a wrong key or no network and `LLM_ENABLED=true`, a profile that isn't pre-built still returns within ~3 s with `source "template"`.
- [ ] In the app, the score card shows "AI-written" under a rewrite and "Template" otherwise.
- [x] On Render (key set as a secret, `LLM_ENABLED=true`, 30/11): `/health → llm.enabled true`, `llm.prebuilt 15`; `/explain` for Wanjiru returns `source "llm"`.
- [ ] `.env` is not tracked: `git check-ignore -v .env`.

---

## Before the demo (5 minutes)

```bash
curl -s --max-time 60 https://greenlend-api.onrender.com/health > /dev/null   # wake Render 2 minutes before
python scripts/smoke_demo.py --country Kenya                                   # must end with "DEMO FLOW OK"
```

- [ ] `curl -s https://greenlend-api.onrender.com/health` shows both `model_versions` (and `llm.enabled` if Step 17 is on).
- [ ] Open the deployed UI on your phone and run one preset and one cohort click.
- [ ] Don't redeploy after recording the video: a redeploy wipes `decisions.sqlite` on Render.
- [ ] Have the backup video ready.
