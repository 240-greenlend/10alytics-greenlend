# Enterprise Surveys: what we have and how to read it

Checked 2026-11-29 against the six `.dta` files in `dataset/`, read with their Stata value labels. This file replaces every "(verify)" in PLAN.md §2.5. **Use these codes, not the ones in older notes.**

The data is firm-level, so it **never goes into git**. Only aggregates go into git (see "Data policy" below).

---

## 1. Files, countries and years

| File (`dataset/`) | Country | Survey round | Fieldwork | Firms | Layout |
|---|---|---|---|---|---|
| `es-Kenya-2025-full-data.dta` | Kenya | 2025 | 2025 | 1,024 | **2025** |
| `es-Uganda-2025-full-data.dta` | Uganda | 2025 | 2025 | 605 | **2025** |
| `es-Rwanda-2023-full-data.dta` | Rwanda | 2023 | 2023–24 | 358 | 2023 |
| `es-Tanzania-2023-full-data.dta` | Tanzania | 2023 | 2023 | 600 | 2023 |
| `es-Ghana-2023-full-data.dta` | Ghana | 2023 | 2023–24 | 713 | 2023 |
| `es-Philippines-2023-full-data.dta` | Philippines | 2023 | 2023–24 | 1,002 | 2023 |
| **Total** | 6 countries | | | **4,302** | |

- The **four Model A countries** (Kenya, Rwanda, Tanzania, Uganda) are all covered, so the story stays in East Africa, around Amina in Nairobi.
- Philippines 2023 is the **standard** Enterprise Survey, not the separate 2024 "Green Economy" survey. It has the same 4 `ge*` variables as the others, but not `ge7b` / `ge8b`.
- Rwanda has only 358 firms, so its sector × size cohorts will be small.
- sha256 hashes are in `artifacts/manifest.json` (source `worldbank_enterprise_surveys`). Run `make check-data`.

## 2. Green Economy module: yes, but reduced

Every file has the same **4 green variables**:

| Code | Question | Answers | Use |
|---|---|---|---|
| `ge7` | Over the last 3 years, did the establishment **monitor its CO2 emissions**? | 1 Yes · 2 No · −9 Don't know | **Green Score** |
| `ge8d` | Over the last 3 years, did it **adopt energy management measures**? | 1 Yes · 2 No · −9 DK · −7 not in business | **Green Score** |
| `ge3` | Did it experience **damage to physical assets from extreme weather**? | 1 Yes · 2 No · −9 DK | **Climate-risk flag**, not green practice |
| `ge3a` | Monetary value of that damage | amount (LCU), only if `ge3` = 1 | optional |

**Not in these surveys:** `ge8b` (climate-related measures) and `ge7b` (type of CO2 target). PLAN's `gs_climate` and `gs_target` therefore **cannot be built**.

Other green-related items:

| Code | Question | Files |
|---|---|---|
| `c32` | Electricity consumption in a typical month (kWh) | all 6 |
| `n2b` | Total annual cost of electricity, last fiscal year | 2023 layout |
| `c32b` | Cost of **monthly** electricity consumption | 2025 layout (×12 for annual) |
| `d2` | Total annual sales, last fiscal year | all 6 |
| `c43` / `c44` | Used on-site solar panels? / % of electricity from solar | 2025 layout only |

## 3. Finance variables: two layouts

The finance questions were split differently in the 2023 and 2025 rounds. `etl_es.py` must harmonise them.

| Concept | 2023 layout (GHA, PHL, RWA, TZA) | 2025 layout (KEN, UGA) |
|---|---|---|
| Access to finance as an obstacle | `k30`: 0 None · 1 Minor · 2 Moderate · 3 Major · 4 Very severe · −7 N/A · −9 DK | same |
| Has a loan / line of credit | `k82`: 1 loan only · 2 credit line only · 3 both · **4 No** · −9 DK | `k82a` loan (1 Yes / 2 No) **and** `k82b` credit line (1 / 2) |
| Applied in the last FY | `k162`: 1 loan · 2 credit line · 3 both · **4 No** | `k162a` loan **and** `k162b` credit line (1 Yes / 2 No) |
| Main reason for not applying | `k17`: 1 No need · 2 Complex procedures · 3 Interest rates · 4 Collateral · 5 Size/maturity insufficient · 6 Didn't think it would be approved · 7 Other · −9 DK | same |
| Outcome of the latest application | `k20a1`: 1 Approved in full · 2 In part · **3 Rejected** · 4 Withdrawn · −6 Still in process · −9 DK | same |
| % of working capital from internal funds | `k3a` (0–100) | same |

**Old codes that do not exist here:** `k8`, `k16`, `k20a`.

## 4. IDs, weights and strata (same in all files)

| Code | Meaning |
|---|---|
| `idstd` | Firm ID (unique within a survey) |
| `wstrict` | Sampling weight, strict eligibility. **Use it for every % we report.** `wmedian` and `wweak` are alternatives. |
| `a1` | Country code (numeric): GHA 16 · RWA 33 · TZA 35 · UGA 36 · KEN 94 · PHL 101. Take the country from the file name. |
| `a4a` | Sampling sector: 1 Food · 2 Chemicals · 3 Other manufacturing · 4 Construction · 5 Retail · 6 Hotels & restaurants · 7 Other services |
| `a6a` | Sampling size: 1 Small (5–19) · 2 Medium (20–99) · 3 Large (100+) |
| `a14y` | Interview year |
| `l1` | Permanent full-time employees |

**Negative codes are never values.** −5, −6, −7, −8 and −9 mean N/A, still in process, does not apply, refused and don't know. Turn them into NA before scoring.

## 5. Weighted first look

Shares are weighted by `wstrict`. Rejection is out of applicants only. "Discouraged" means the firm did not apply for reasons 2–6 of `k17`.

| | Ghana 23 | Kenya 25 | Philippines 23 | Rwanda 23 | Tanzania 23 | Uganda 25 |
|---|---|---|---|---|---|---|
| Finance a major / very severe obstacle | 31% | 39% | 12% | 23% | 41% | 23% |
| Has a loan or credit line | 21% | 47% | 20% | 42% | 17% | 25% |
| Applied last FY | 13% | 27% | 12% | 30% | 14% | 21% |
| Discouraged borrower | 31% | 30% | 17% | 31% | 34% | 33% |
| Rejected (of applicants) | 9% | 2% | 4% | 0% | 12% | 0% |
| Mean % working capital from internal funds | 79 | 63 | 85 | 74 | 92 | 65 |
| Monitors CO2 (`ge7`) | 12% | 13% | 17% | 5% | 14% | 30% |
| Energy management (`ge8d`) | 13% | 30% | 27% | 18% | 58% | 47% |
| Weather damage (`ge3`) | 9% | 9% | 18% | 10% | 5% | 8% |
| Solar (`c43`) | — | 9% | — | — | — | 13% |
| Electricity cost ÷ sales computable | 90% | 98% | 95% | 99% | 84% | 89% |

Reading: being discouraged (about 30%) is far more common than being rejected (0–12%). That supports giving `fg_rejected` the "rejected **or** discouraged" definition.

## 6. Data policy

- The `.dta` files and anything firm-level (`data/processed/es_firms.parquet`, a per-firm matrix) stay **local**. `idstd` and `wstrict` are already in `data_policy.PERSON_LEVEL_COLUMNS`.
- Only aggregates go into git:
  - `artifacts/green_matrix_country.parquet`: one row per country, already on the allow-list.
  - optionally a sector × size cohort table with n ≥ 20 firms. It needs a new allow-list entry in **both** `.gitignore` and `artifacts.COMMITTED_PATTERNS`, agreed with Hà.
- `data_source` of committed tables: `es_microdata_aggregated`.
