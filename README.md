# GreenLend Copilot

An AI copilot for loan officers in emerging markets. It finds people who are underserved but likely to adopt formal finance, flags where green lending should start, and explains every score. The officer makes the final decision.

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Team 240. See [PLAN.md](PLAN.md) for the plan and [BUILD_STEPS.md](BUILD_STEPS.md) for the build guide.

> Work in progress: the full README (demo links, architecture, metrics) comes in Step 18.

## Setup

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # Python 3.12 (.python-version)
brew install libomp                                     # macOS only, needed by LightGBM (Linux: libgomp1, packages.txt)
pip install -r requirements.txt && pip install -e .     # versions are pinned: the model is a pickle
```

## Get the data

**No raw or row-level data is committed to this repo**, and Git LFS is not used. The source licences don't allow redistribution, and the files are large. Each teammate downloads the files below into `dataset/` (gitignored) using **exactly these file names**.

| Expected path | Source | Where to get it | Downloaded |
|---|---|---|---|
| `dataset/Financial_Inclusion_in_Africa_Train.csv` | Zindi, *Financial Inclusion in Africa* | [zindi.africa/competitions/financial-inclusion-in-africa](https://zindi.africa/competitions/financial-inclusion-in-africa) → Data (login required; rename `Train.csv`) | 2026-11-28 |
| `dataset/Financial_Inclusion_in_Africa_Test.csv` | Same | Same → `Test.csv` | 2026-11-28 |
| `dataset/Financial_Inclusion_in_Africa_VariableDefinitions.csv` | Same | Same → `VariableDefinitions.csv` | 2026-11-28 |
| `dataset/findex_microdata_2025_labelled_update112425.csv` | World Bank, Global Findex 2025 microdata (update of 2025-11-24) | [World Bank Microdata Library](https://microdata.worldbank.org) → search "Global Findex 2025" (registration required) | 2026-11-28 |
| `dataset/Findex_Country_Level.xlsx` | World Bank, Global Findex 2025 country-level database | [worldbank.org/en/publication/globalfindex](https://www.worldbank.org/en/publication/globalfindex) → Data | 2026-11-28 |
| `dataset/Financial_Access_Survey.csv` | IMF, Financial Access Survey (FAS 9.0.0) | [data.imf.org](https://data.imf.org) → Financial Access Survey → export all countries, all years (CSV) | 2026-11-28 |
| `dataset/es-Kenya-2025-full-data.dta` | World Bank, Enterprise Surveys, Kenya 2025 (full data, Stata) | [World Bank Microdata Library](https://microdata.worldbank.org) or [enterprisesurveys.org](https://www.enterprisesurveys.org) → Data → Kenya 2025 (registration required) | 2026-11-28 |
| `dataset/es-Uganda-2025-full-data.dta` | Same, Uganda 2025 | Same | 2026-11-28 |
| `dataset/es-Rwanda-2023-full-data.dta` | Same, Rwanda 2023 | Same | 2026-11-28 |
| `dataset/es-Tanzania-2023-full-data.dta` | Same, Tanzania 2023 | Same | 2026-11-28 |
| `dataset/es-Ghana-2023-full-data.dta` | Same, Ghana 2023 | Same | 2026-11-28 |
| `dataset/es-Philippines-2023-full-data.dta` | Same, Philippines 2023 | Same | 2026-11-28 |

Enterprise Surveys variables, layouts and codes: [docs/es_codebook.md](docs/es_codebook.md).

Then check that your files match the ones the team used. Each file's size and sha256 are recorded in [`artifacts/manifest.json`](artifacts/manifest.json):

```bash
make check-data          # or: python scripts/check_data.py
```

- `OK` means the file is byte-identical.
- `MISSING` means you need to download it.
- `MISMATCH` means you have a different version. Re-download the one listed above. Only record a new hash (`python scripts/check_data.py --update <path>`) if the team agrees to change the dataset version.

### What is and isn't in git

Rules: no raw or row-level data in git, an explicit allow-list for `artifacts/` (see `.gitignore`), every committed table has a `data_source` column, and cohorts with fewer than 20 people are suppressed. [`tests/test_data_policy.py`](tests/test_data_policy.py) enforces this on every git-tracked parquet.

| Path | In git? | Contents | `data_source` → source above |
|---|---|---|---|
| `dataset/` | ❌ | Raw downloads | — |
| `data/processed/` | ❌ | Cleaned row-level tables; rebuild with `make etl` | — |
| `artifacts/model_a_*.joblib` | ✅ | Trained model pipelines (no training rows; SHAP explainer rebuilt at startup) | Zindi / Findex microdata |
| `artifacts/*.json` | ✅ | `manifest.json` (raw-data hashes, model versions, sha256 of every artifact, library versions), `metrics.json` | — |
| `artifacts/priority_cohorts.parquet` | ✅ | Unbanked cohorts (country × location × phone × job), n ≥ 20 | `zindi_financial_inclusion_africa` → Zindi |
| `artifacts/country_clusters.parquet` | ✅ | Country-level clusters | `worldbank_findex_2025_country` + `imf_fas` → Findex country-level, IMF FAS |
| `artifacts/green_matrix_country.parquet` | ✅ | Country-level Finance Gap × Green, aggregated from ES microdata (weighted) | `es_microdata` → Enterprise Surveys |
| `data/processed/es_firms.parquet` | ❌ | Per-firm ES scores (row-level), local only | — |
| `artifacts/priority_list.parquet` | ❌ | Per-person list, local runs only | — |
| `artifacts/decisions.sqlite` | ❌ | Accept / Edit / Reject log | — |

## Common commands

```bash
make check-data   # verify downloads
make etl          # dataset/ → data/processed/
make pipeline     # ETL + train + priority → artifacts/ (always in this order)
make verify       # rerun train + priority in a temp folder; must reproduce artifacts/ exactly
make test         # includes tests/test_artifacts.py: hashes, versions, allow-list, budget
```

**Optional AI-written explanations (Step 17):** off by default. To try them locally:

```bash
cp .env.example .env                # .env is gitignored; paste the key into ANTHROPIC_API_KEY=
                                    # and set LLM_ENABLED=true
make api                            # the Makefile loads .env; /explain returns source "llm" when the rewrite passes the guardrail
```

**Pre-built rewrites for the demo:** so the presets and top cohorts don't wait on (or pay for) a live call, generate them once, read them, and commit them:

```bash
make llm-cache ARGS="--dry-run"     # see the templates that would be sent (no call)
make llm-cache                      # presets + top 10 cohorts → artifacts/llm/rewrites.json
# read every entry; set "reviewed": true on the good ones (or ARGS="--approve" for all)
git add artifacts/llm/rewrites.json
```

Only reviewed entries whose template is unchanged are served (`source: "llm"`, instant, survives restarts); `/health → llm.prebuilt` shows how many. Re-running keeps unchanged entries; after retraining, changed templates get new rewrites.

Any timeout (3 s), error or rejected rewrite falls back to the template text. `/health → llm` shows the counters. On Render, set `ANTHROPIC_API_KEY` as a secret, then `LLM_ENABLED=true`.

**Changing a library version:** the model is a pickle, so `scikit-learn` and `LightGBM` must match the versions in `manifest.json → environment`. To upgrade, edit the pins in `requirements.txt`, then run `make pipeline` and commit both together.
```
