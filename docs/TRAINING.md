# Training Model A (Africa): how to run it yourself

Step 5 of [BUILD_STEPS.md](../BUILD_STEPS.md). Code: [`src/greenlend/train_a.py`](../src/greenlend/train_a.py). A full run takes about 15 seconds on a laptop.

---

## 1. One-time setup

```bash
cd 10alytics-greenlend
source .venv/bin/activate                 # every new terminal
# first time only:
#   python3.12 -m venv .venv && source .venv/bin/activate
#   brew install libomp                   # macOS, needed by LightGBM
#   pip install -r requirements.txt && pip install -e .
```

The raw files must be in `dataset/` (see README → "Get the data").

```bash
make etl        # checks sha256 of the raw files, then writes data/processed/zindi_clean.parquet
```

## 2. Smoke run first (5 seconds, writes to /tmp)

```bash
make train-quick
```
This uses 3 folds and 60 trees and writes to `/tmp/greenlend-quick/`. It never touches `artifacts/`. Use it to check that everything works after changing code.

## 3. Full training run

```bash
make train      # = python -m greenlend.train_a --model africa
```

It writes three files to `artifacts/`:

| File | What it is | Commit it? |
|---|---|---|
| `model_a_africa.joblib` | The final pipeline (encoder + LightGBM), refit on all 23,524 labelled rows. ~1.4 MB, no data rows inside. | ✅ |
| `metrics.json` | Every number: CV, hold-out, `bankable_bar`, fairness, calibration | ✅ |
| `manifest.json` | Gets a `models.africa` entry (version, date, git commit, data hash, `bankable_bar`). The `data` section is kept. | ✅ |

### Options
```bash
python -m greenlend.train_a --seed 7                 # different random split (check stability)
python -m greenlend.train_a --out-dir /tmp/exp1      # experiment without touching artifacts/
python -m greenlend.train_a --calibrate              # optional upgrade: no class weights + isotonic calibration
```
- Hyperparameters live in the `Config` dataclass at the top of `train_a.py`: `n_estimators`, `learning_rate`, `num_leaves`, `n_splits`, `test_size`, `top_k`.
- `--out-dir` writes its own `manifest.json` there. Copy `artifacts/manifest.json` into that folder first if you want the data hashes in it.

---

### Then build the priority cohorts (Step 6)
```bash
make priority   # = python -m greenlend.priority
```
Uses the winner, config and `bankable_bar` from `metrics.json` (never recomputes the bar), scores every row out-of-fold, and writes:
- `priority_cohorts.parquet` ✅ commit (aggregates, cohorts < 20 suppressed, passes `check_table`)
- `priority_list.parquet` ❌ local only (one row per person; gitignored, never deployed)
- a `priority` section in `metrics.json` (X% overall and per country, suppression)

`make train` rewrites `metrics.json` and drops that section, so **always run `make priority` after `make train`** (or `make pipeline`).

## 4. What the run does

```
Zindi 23,524 rows
├─ 20% hold-out (stratified on bank_account × country) ── untouched until step ④
└─ 80% train
   ├─ ① 5-fold CV: LogReg baseline vs LightGBM → PR-AUC, ROC-AUC, recall@top-10%
   ├─ ② winner = best mean CV PR-AUC
   └─ ③ bankable_bar = median out-of-fold score of account holders   ← the ONLY threshold the product uses
④ refit winner on the 80% → score the hold-out once → metrics, fairness at bankable_bar, calibration
⑤ refit winner on all rows → model_a_africa.joblib
```

Why these choices:
- **Accuracy is not used.** Predicting "no account" for everyone already scores 86%.
- **The bar comes from out-of-fold scores**, so it isn't flattered by the model having seen those people.
- **The final model is refit on all rows** (standard practice). The numbers you report are the hold-out numbers from step ④.

---

## 5. Reading the console output

Reference run: 2026-11-28, seed 42, LightGBM 4.7, scikit-learn 1.9. Your numbers should match to about the third decimal on the same versions.

```
Data: 23,524 rows · base rate 14.1% · train 18,819 / hold-out 4,705
CV logreg  PR-AUC 0.565 ± 0.007 · ROC-AUC 0.854 · recall@10% 0.431
CV lgbm    PR-AUC 0.577 ± 0.011 · ROC-AUC 0.855 · recall@10% 0.445
Winner: lgbm · bar policy per_country · global bar 0.7539 · per country: Kenya 0.824 · Rwanda 0.604 · Tanzania 0.756 · Uganda 0.681 (F1 threshold 0.6858, reference only)
Hold-out lgbm: PR-AUC 0.547 · ROC-AUC 0.846 · X% (unbanked flagged) 7.0% (global bar: 6.0%)
  fairness recall gap       global bar → per-country bar
  gender                   11.9 pts →  11.6 pts  ⚠ gap > 10 pts
  location                 29.4 pts →  27.4 pts  ⚠ gap > 10 pts
  country                  28.7 pts →   3.2 pts
  gender_x_location        39.0 pts →  37.2 pts  ⚠ gap > 10 pts
lgbm − logreg: CV PR-AUC better in 5/5 folds · hold-out PR-AUC +0.017 [95% CI -0.002, +0.035] · recall_at_10 -0.011 [-0.032, +0.013]
Bar sensitivity (hold-out X%): p25 26.6% · p50 7.0% · p75 1.3%
Bar check: deployed model flags 6.0% of the unbanked vs reference X% 7.0% (ok)
```

| Line | How to read it |
|---|---|
| PR-AUC 0.547 | About **3.9×** the base rate (0.141), which is what a random ranking would score. Main headline metric. |
| ROC-AUC 0.846 | Good ranking overall |
| recall@10% 0.42 | Calling the top 10% by score finds 42% of all account holders. A random 10% would find 10%. |
| bar policy per_country | One `bankable_bar` per country = median OOF score of that country's account holders (team decision 2026-11-28). `--bar-policy global` gives the old single bar. Scores are inflated by class weights, which is why the bars are high (see calibration below). |
| X% 7.0% | On the hold-out, **7% of the unbanked** look at least as bankable as a typical account holder in their country (6.0% with one global bar). Step 6 recomputes X% out-of-fold on all rows. |
| fairness global → per-country | The per-country bar closes the **country** gap (28.7 → 3.2) but barely moves gender / location (see §7). These are **findings to report**, not bugs. |
| lgbm − logreg | LightGBM wins in 5/5 folds, but the hold-out PR-AUC gain (+0.017) has a 95% CI that includes 0, and recall@10% is a tie. Report it as "consistently but only slightly better" (LIMITS.md B7). |
| Bar sensitivity | X% if the bar were the 25th / 50th / 75th percentile of account holders' scores: **1% to 27%** depending on strictness (LIMITS.md B5). |

---

## 6. Key fields in `metrics.json`

| Field | Use it for |
|---|---|
| `holdout.pr_auc`, `holdout.roc_auc`, `holdout.recall_at_10` | Slide "Model results", MODEL_CARD |
| `holdout.baseline_logreg` | "vs baseline" comparison |
| `cv.<model>.<metric>.mean/std` | Stability (± across folds) |
| `bar_policy`, `bankable_bar_by_country` | The operating bars (one per country). Used by Step 6 (cohorts) and Step 9 (API segment). **Never recompute them elsewhere.** |
| `bankable_bar` | Overall median, kept for reference (the operating bar when `bar_policy == "global"`) |
| `bankable_bar_source` | Where the bar came from: `oof_5fold` (out-of-fold scores of the CV models) |
| `bankable_bar_check` | Proof the bar fits the **deployed** model: share of the unbanked the final model scores ≥ bar vs the hold-out X%. `ok` if within 3 pts. If `ok` is false, don't ship: the bar and the model are on different scales. |
| `holdout.at_bankable_bar`, `holdout.at_global_bar` | Flag rate, recall, precision and X% at the operating bars, and at one global bar for comparison |
| `bar_sensitivity.p25/p50/p75` | Bars, hold-out metrics and fairness gaps if the bar were that percentile |
| `model_comparison` | LightGBM − LogReg: per-fold CV differences and a paired bootstrap 95% CI on the hold-out |
| `fairness_at_bankable_bar`, `fairness_at_global_bar`, `fairness_comparison` | Fairness table, before/after the per-country bar (slide + MODEL_CARD) |
| `calibration_bins` | Evidence that the score is not a probability |
| `reference_only.f1_threshold` | Reference only, not used anywhere |

**Calibration (reference run):** the score is clearly inflated, which confirms the "Inclusion score, not probability" rule.

| Mean score in bin | 0.17 | 0.27 | 0.37 | 0.51 | 0.70 | 0.90 |
|---|---|---|---|---|---|---|
| Actual account rate | 6.8% | 6.2% | 10.4% | 19.1% | 29.4% | 59.2% |

---

## 7. Fairness: what the reference run shows

At the operating bar on the hold-out, **recall** = share of real account holders the model flags. A lower recall means the model is worse at recognising bankable people in that group.

**Decision (2026-11-28): one `bankable_bar` per country.** With one global bar all four groupings were flagged. The full before/after table is in [LIMITS.md C2](LIMITS.md) (slide "Fairness" + MODEL_CARD). Summary of the recall gaps:

| Grouping | One global bar | Bar per country |
|---|---|---|
| Gender | 11.9 pts ⚠ | 11.6 pts ⚠ |
| Location | 29.4 pts ⚠ | 27.4 pts ⚠ |
| Country | 28.7 pts ⚠ | **3.2 pts ✅** |
| Gender × location | 39.0 pts ⚠ | 37.2 pts ⚠ |
| Female · Rural recall | 26.8% | 28.1% |

**Interpretation:** the country fix works for countries only. The gender and urban/rural gaps exist *inside* each country. Gender is not an input, but the model relies on signals (formal job, education, urban) that rural women have less of. This is the expected effect of proxies (EDA §5 and LIMITS.md C1).

**Don't "fix" the rest silently.** Options to discuss as a team:
1. **Report it** (done): fairness slide + MODEL_CARD.
2. **Use it in the product:** the cohort view (Step 6) lets Amina deliberately target rural women's segments, ranked *within* the segment rather than against urban men.
3. **Further group-specific bars** (e.g. country × location): a policy choice with legal and ethical weight. Only with an explicit team decision. Bars by gender are ruled out.

Small groups (e.g. Uganda, 36 account holders in the hold-out) give noisy recall. Treat country gaps as indicative.

---

## 8. After training: checklist

- [ ] LightGBM PR-AUC ≥ LogReg (if not, the winner is LogReg; that's fine, just report it)
- [ ] Hold-out PR-AUC well above the base rate 0.141
- [ ] Calibration bins rise monotonically at the top (a ranking still works even if the mid bins wobble)
- [ ] X% between ~3% and ~30%: plausible
- [ ] Fairness flags reviewed; numbers copied to [LIMITS.md](LIMITS.md) (B2, B4–B7, C2)
- [ ] `make test` passes (includes `tests/test_data_policy.py`)
- [ ] `make priority` run again (train rewrites `metrics.json`); `tests/test_artifacts.py` fails if you forget
- [ ] `make verify` reproduces the artifacts (optional, ~1 min)
- [ ] Commit: `git add artifacts/model_a_africa.joblib artifacts/metrics.json artifacts/manifest.json artifacts/priority_cohorts.parquet`

### Where the numbers go in LIMITS.md
| Section | `metrics.json` field |
|---|---|
| B2 calibration table | `calibration_bins` |
| B4 bars per country | `bankable_bar_by_country`, `bankable_bar` |
| B5 X% sensitivity | `bar_sensitivity`, `priority.x_pct_sensitivity` |
| B6 PR-AUC / ROC-AUC / recall@10% / baseline | `holdout.*`, `holdout.baseline_logreg` |
| B7 LightGBM vs baseline | `model_comparison` |
| C2 fairness table | `fairness_at_global_bar`, `fairness_at_bankable_bar` |

---

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `zindi_clean.parquet not found` | `make etl` |
| `Library not loaded: libomp.dylib` | `brew install libomp` (macOS) |
| `make: python: command not found` / `No module named greenlend` | `source .venv/bin/activate` |
| `MISMATCH` during `make etl` | Your raw file differs from the team's; re-download (README) |
| Numbers differ slightly from §5 | Different library versions or CPU threads. Small differences (±0.005) are normal; big ones mean different data, so run `make check-data`. |
| Want to compare settings | Use `--out-dir /tmp/expN` per experiment, then diff the `metrics.json` files |
