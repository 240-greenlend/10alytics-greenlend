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
Winner: lgbm · bankable_bar = 0.7539 (F1 threshold 0.6858, reference only)
Hold-out lgbm: PR-AUC 0.547 · ROC-AUC 0.846 · X% (unbanked flagged) 6.0%
Bar check: deployed model flags 5.0% of the unbanked vs reference X% 6.0% (ok)
  fairness gender            recall gap 11.9 pts  ⚠ gap > 10 pts
  fairness location          recall gap 29.4 pts  ⚠ gap > 10 pts
  fairness country           recall gap 28.7 pts  ⚠ gap > 10 pts
  fairness gender_x_location recall gap 39.0 pts  ⚠ gap > 10 pts
```

| Line | How to read it |
|---|---|
| PR-AUC 0.547 | About **3.9×** the base rate (0.141), which is what a random ranking would score. Main headline metric. |
| ROC-AUC 0.846 | Good ranking overall |
| recall@10% 0.42 | Calling the top 10% by score finds 42% of all account holders. A random 10% would find 10%. |
| LGBM vs LogReg | LightGBM wins, but only **narrowly**: CV PR-AUC +0.012, hold-out +0.017, and on the hold-out LogReg's recall@10% is slightly higher (0.432 vs 0.421). Say so honestly. LightGBM is kept because it learns country-specific patterns (EDA: codings differ by country). |
| bankable_bar 0.754 | "At least as bankable as a typical account holder". Scores are inflated by class weights, which is why the bar is high (see calibration below). |
| X% 6.0% | On the hold-out, **6% of the unbanked** look at least as bankable as a typical account holder. Step 6 recomputes X% on all rows. |
| ⚠ fairness gaps | See §7. These are **findings to report**, not bugs. |

---

## 6. Key fields in `metrics.json`

| Field | Use it for |
|---|---|
| `holdout.pr_auc`, `holdout.roc_auc`, `holdout.recall_at_10` | Slide "Model results", MODEL_CARD |
| `holdout.baseline_logreg` | "vs baseline" comparison |
| `cv.<model>.<metric>.mean/std` | Stability (± across folds) |
| `bankable_bar` | Used by Step 6 (cohorts) and Step 9 (API segment). **Never recompute it elsewhere.** |
| `bankable_bar_source` | Where the bar came from: `oof_5fold` (out-of-fold scores of the CV models) |
| `bankable_bar_check` | Proof the bar fits the **deployed** model: share of the unbanked the final model scores ≥ bar vs the hold-out X%. `ok` if within 3 pts. If `ok` is false, don't ship: the bar and the model are on different scales. |
| `holdout.at_bankable_bar` | Flag rate, recall, precision and X% at the operating point |
| `fairness_at_bankable_bar` | Fairness table (slide + MODEL_CARD) |
| `calibration_bins` | Evidence that the score is not a probability |
| `reference_only.f1_threshold` | Reference only, not used anywhere |

**Calibration (reference run):** the score is clearly inflated, which confirms the "Inclusion score, not probability" rule.

| Mean score in bin | 0.17 | 0.27 | 0.37 | 0.51 | 0.70 | 0.90 |
|---|---|---|---|---|---|---|
| Actual account rate | 6.8% | 6.2% | 10.4% | 19.1% | 29.4% | 59.2% |

---

## 7. Fairness: what the reference run shows

At `bankable_bar` on the hold-out, **recall** = share of real account holders the model flags. A lower recall means the model is worse at recognising bankable people in that group.

| Group | Recall | Flag rate | X% (unbanked flagged) |
|---|---|---|---|
| Female | 39.8% | 8.7% | 5.2% |
| Male | 51.7% | 16.1% | 7.3% |
| Rural | 32.4% | 7.2% | 3.8% |
| Urban | 61.8% | 18.6% | 9.5% |
| **Female · Rural** | **26.8%** | 4.7% | 2.5% |
| Male · Urban | 65.8% | 23.0% | 9.3% |

**Interpretation:** gender is not an input, but the model still recognises bankable **rural women** far less well. It relies on signals (formal job, education, urban) that rural women have less of. This is the expected effect of proxies (EDA §5 and LIMITS.md C1).

**Don't "fix" this silently.** Options to discuss as a team:
1. **Report it** (minimum): fairness slide + MODEL_CARD. Already computed.
2. **Use it in the product:** the cohort view (Step 6) lets Amina deliberately target rural women's segments, ranked *within* the segment rather than against urban men.
3. **Group-specific thresholds:** possible, but this is a policy choice with legal and ethical weight. Only do it with an explicit team decision, and document it.

Small groups (e.g. Uganda, 36 account holders in the hold-out) give noisy recall. Treat country gaps as indicative.

---

## 8. After training: checklist

- [ ] LightGBM PR-AUC ≥ LogReg (if not, the winner is LogReg; that's fine, just report it)
- [ ] Hold-out PR-AUC well above the base rate 0.141
- [ ] Calibration bins rise monotonically at the top (a ranking still works even if the mid bins wobble)
- [ ] X% between ~3% and ~30%: plausible
- [ ] Fairness flags reviewed; numbers copied to [LIMITS.md](LIMITS.md) (`[after Step 5]` placeholders)
- [ ] `make test` passes (includes `tests/test_data_policy.py`)
- [ ] Commit: `git add artifacts/model_a_africa.joblib artifacts/metrics.json artifacts/manifest.json`

### Where the numbers go in LIMITS.md
| Placeholder | `metrics.json` field |
|---|---|
| B2 calibration table | `calibration_bins` |
| B4 `bankable_bar` | `bankable_bar` |
| B5 PR-AUC / ROC-AUC / recall@10% / baseline | `holdout.*`, `holdout.baseline_logreg` |
| C1 audit result | `fairness_at_bankable_bar` |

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
