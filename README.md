# GreenLend Copilot

An AI copilot for loan officers in emerging markets. It finds people who are underserved but likely to adopt formal finance, flags where green lending should start, and explains every score. The officer makes the final decision.

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Team 240. See [PLAN.md](PLAN.md) for the plan and [BUILD_STEPS.md](BUILD_STEPS.md) for the build guide.

> Work in progress: the full README (demo links, architecture, metrics) comes in Step 18.

## Setup

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # any Python ≥ 3.11
brew install libomp                                     # macOS only, needed by LightGBM
pip install -r requirements.txt && pip install -e .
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
| *(pending)* | World Bank, Enterprise Surveys | [enterprisesurveys.org](https://www.enterprisesurveys.org) | — |

Then check that your files match the ones the team used. Each file's size and sha256 are recorded in [`artifacts/manifest.json`](artifacts/manifest.json):

```bash
make check-data          # or: python scripts/check_data.py
```

- `OK` means the file is byte-identical.
- `MISSING` means you need to download it.
- `MISMATCH` means you have a different version. Re-download the one listed above. Only record a new hash (`python scripts/check_data.py --update <path>`) if the team agrees to change the dataset version.

### What is and isn't in git

| Path | In git? | Contents |
|---|---|---|
| `dataset/` | ❌ | Raw downloads |
| `data/processed/` | ❌ | Cleaned row-level tables; rebuild with `make etl` |
| `artifacts/*.joblib` | ✅ | Trained model pipelines and explainers (no training rows) |
| `artifacts/*.json` | ✅ | `manifest.json` (data hashes, model versions), `metrics.json` |
| `artifacts/green_matrix_country.parquet` | ✅ | Country-level aggregates only |
| other `artifacts/*` (e.g. `priority_list.parquet`) | ❌ | Row-level outputs; rebuild with `make pipeline` |

## Common commands

```bash
make check-data   # verify downloads
make etl          # dataset/ → data/processed/
make pipeline     # ETL + training → artifacts/
make test
```
