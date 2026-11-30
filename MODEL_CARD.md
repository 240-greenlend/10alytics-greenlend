# Model card: GreenLend Copilot

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Team 240 · Last updated 2026-11-30.

Every number below comes from a committed artifact:
- `artifacts/metrics.json`: Model A Africa;
- `artifacts/metrics_global.json`: Model A-Global;
- `artifacts/green_checks.json`: Green Score checks;
- `artifacts/country_clusters.json`: Country Lens.

`make verify` reproduces them from the raw data. Limits are discussed in full in [docs/LIMITS.md](docs/LIMITS.md); this card summarises them.

---

## 1. Model details

| | Model A Africa (deployed in the app) | Model A-Global (scale path, API only) |
|---|---|---|
| Version | `africa-2026-11-29-9339330` | `global-2026-11-30-1f93233` |
| Task | Binary classification, used as a **ranking score**: does this adult look like people who already have a bank account? | Same, on Global Findex 2025 |
| Algorithm | scikit-learn `Pipeline(ColumnTransformer → LightGBM)`, 400 trees, learning rate 0.05, 31 leaves, class weights; chosen over logistic regression by 5-fold CV PR-AUC | Same recipe, fitted and scored with the survey weight `wgt` |
| Output | `inclusion_score` in 0–1, shown as 0–100. **Not calibrated, not a probability** | Same |
| Operating point | `bankable_bar` per country = median out-of-fold score of that country's account holders | Bar per economy = **weighted** median out-of-fold score of account holders |
| Explanations | SHAP TreeExplainer summed per original feature (with the base value they add up to the raw log-odds), top 3 positive and top 3 negative signals, template text, rule-based first product | Same, with Findex phrases and product rule |
| Libraries | Python 3.12, scikit-learn 1.9.1, LightGBM 4.7.0, SHAP 0.54.1, pandas 3.1.1, numpy 2.5.5 (pinned; the model is a pickle) | Same |
| Owners | Hà (models, service), Ramsey (API, UI), Refilwe (green matrix, Country Lens) | |

## 2. Intended use

- **Intended use:** decision support for **outreach**. A loan officer picks which groups of unbanked adults to approach first, and with which entry product: a mobile-money wallet, group savings, a micro-loan, an agri input loan, or a salary account. The officer accepts, edits or rejects every suggestion.
- **Intended users:** loan officers and product teams at banks, microfinance institutions and fintechs in East Africa.
- **Out of scope:**
  - **Credit decisions.** The model predicts account *adoption*, not repayment. Any loan still needs the lender's own underwriting.
  - Scoring individuals for anything that affects their rights without human review.
  - Reading the score as a probability ("70% chance").
  - Countries outside Kenya, Rwanda, Tanzania and Uganda for Model A Africa. A-Global covers 140 economies but is not used by the app's screens.
- **Not inputs:** gender is never a model feature. It is rejected by the API (422), stripped by the service, and used only to audit outcomes.

## 3. Training data

| | Model A Africa | Model A-Global |
|---|---|---|
| Source | Zindi *Financial Inclusion in Africa* (FinAccess / FinScope surveys) | World Bank Global Findex 2025 microdata (2024 fieldwork) |
| Rows | 23,524 adults: Rwanda 2016 (8,735), Tanzania 2017 (6,620), Kenya 2018 (6,068), Uganda 2018 (2,101) | 144,090 adults, 140 economies, survey-weighted |
| Target | `bank_account` (14.1% Yes) | `account`, which **includes mobile money** (71% weighted) |
| Features | country, location type, phone access, relationship with household head, marital status, education, job type, household size, age | economy, location type, phone, education (3 levels), in/out of the workforce, income quintile, age |
| Not used | gender (audit only), year (duplicates country), unique id | gender (audit only), every account-derived column (leakage guard: only 13 raw columns are read) |

- **Data handling:** Pandera validation; "don't know" and refused answers become an `Unknown` level.
- **What is in the repo:** no raw or row-level data. A test enforces that published tables are aggregates of at least 20 people or firms with a `data_source` column.
- **Known data issues:**
  - Tanzania's urban/rural label looks inverted, so location is never given as a reason for Tanzania.
  - Job categories differ by country: Tanzania and Uganda have no "Farming" code.
  - Each country was surveyed in a different year, so "country" also carries time effects.

## 4. Evaluation (Model A Africa)

20% stratified hold-out (4,705 people), never used for training or choosing the model. 5-fold CV on the other 80%.

| Metric | LightGBM (deployed) | Logistic regression baseline | Random |
|---|---|---|---|
| **PR-AUC** (primary) | **0.547** | 0.531 | 0.141 |
| ROC-AUC | 0.846 | 0.837 | 0.5 |
| Recall in the top 10% | 0.421 | 0.432 | 0.10 |
| CV PR-AUC | 0.577 ± 0.011 | 0.565 ± 0.007 | |

- **LightGBM vs the baseline:** LightGBM wins in 5 of 5 folds, but by a small margin: +0.012 CV PR-AUC, and +0.017 on the hold-out (paired bootstrap 95% CI −0.002 to +0.035). Recall in the top 10% is a tie.
- **Bars per country:** Kenya 0.824 · Rwanda 0.604 · Tanzania 0.756 · Uganda 0.681. The overall median, 0.754, is kept for reference.
- **X%, the headline:** 7.0% of the unbanked (1,406 of 20,212, out-of-fold) score at least as high as a typical account holder in their country.
  - By country: Kenya 8.8% · Rwanda 10.0% · Tanzania 2.6% · Uganda 4.0%.
  - It depends on how strict the bar is: 1.4% at the 75th percentile, 25.7% at the 25th.
- **Calibration:** the score is inflated by class weights. A score of 0.90 matches about a 59% account rate in the hold-out, so the UI never shows it as a probability.
- **Deployed-model check:** the final model, refit on all rows, flags 6.0% of the unbanked against the hold-out reference of 7.0% (tolerance 3 pts).

**A-Global** (hold-out, 28,818 people, weighted):
- Overall: ROC-AUC **0.877**, PR-AUC 0.945 (base rate 0.707).
- By region: 0.81–0.89. Kenya 0.80, Tanzania 0.75, Uganda 0.80. Rwanda is not in Findex 2025.
- Recall in the top 10% is uninformative at this base rate (its maximum is 0.14).

## 5. Fairness

**Recall at the bankable bar** is the share of real account holders that the model recognises. It is measured on the hold-out, and a gap above 10 pts is flagged.

| Grouping | One global bar | Bar per country (deployed) |
|---|---|---|
| Country | 28.7 pts ⚠ | **3.2 pts** |
| Gender (female 41.9%, male 53.5%) | 11.9 pts ⚠ | 11.6 pts ⚠ |
| Location (rural 35.3%, urban 62.7%) | 29.4 pts ⚠ | 27.4 pts ⚠ |
| Gender × location (rural women 28.1%, urban men 65.3%) | 39.0 pts ⚠ | 37.2 pts ⚠ |

- **The bar per country closes the country gap but not the others.** The gender and rural gaps exist *inside* each country. On out-of-fold scores, the gender gap is 4–14 pts in every country, and the rural gap is 32–43 pts in Kenya, Rwanda and Uganda.
- **Why the gaps remain:** gender is not an input, but the model relies on formal jobs, education and urban location, which rural women have less of.
- **What the cost was:** precision fell from 56% to 53% with the per-country bar.
- **What the product does about it:**
  - The app shows **groups of 20 or more**, never individuals.
  - The Portfolio's Rural filter lets officers rank rural groups on their own.
  - Every suggestion needs a human Accept, Edit or Reject.
  - The fairness table is shown in the app.
- **Ruled out:** bars by gender. Gender is never used to decide.
- **Small groups:** Uganda has 36 account holders in the hold-out, so country recall is indicative only.

## 6. Explanations and the optional LLM layer

- **Template text:** written from the SHAP signals as "signals that raise / lower the score", never "because". Country and economy are market context and are never given as reasons.
- **Optional Claude rewrite** (`LLM_ENABLED`; off by default in the code, **on in the demo**):
  - it has 3 s to answer;
  - a guardrail checks that the score and the product are kept, the text stays within 700 characters, and there are no banned words ("probability", "%", "because", "creditworthy", gender words);
  - anything else falls back to the template;
  - only the template paragraph is sent, with no profile, gender or IDs.
- **Pre-built rewrites:** the 5 sample customers and the top 10 groups have rewrites made ahead of time and **read by a person**. In that review, 3 of 15 passed the guardrail but still broke our rules: two added advice, and one wrongly called a 9-point gap "just below". They were redone, and one was trimmed by hand.
- **Live rewrites:** any other profile gets a live rewrite with no human review. The app labels it "AI-written".

## 7. Related components (not ML predictions)

- **Green lending matrix:** 3,300 firms from World Bank Enterprise Surveys microdata (Kenya 2025, Uganda 2025, Ghana, Rwanda and Tanzania 2023).
  - **Finance Gap Score:** finance as an obstacle 0.35, no credit 0.25, rejected 0.25, self-financed 0.15.
  - **Green Score:** CO₂ monitoring 0.35, energy management 0.35, electricity intensity 0.30.
  - Firms above both pooled medians are a "priority for green lending": **23.2%** of firms (Tanzania 45.1% … Rwanda 13.6%).
  - **Robustness:** ±20% on any weight moves at most 1.9% of firms; equal weights give 21.3%.
  - **A proxy, not an environmental rating.**
- **Country Lens:** k-means (k = 4 by silhouette) on 35 Sub-Saharan countries, using Findex 2024 and IMF FAS data. Where next: **Tanzania**. Rwanda (2017 data) is placed, not fitted.
- **No synthetic data** is used anywhere. The planned synthetic firm demo was cancelled once real microdata arrived.

## 8. Limitations

- One job type per person: the survey records a single income source, but real livelihoods are often mixed (farming plus trading, casual work, remittances). The score, the reasons and the product rule see only that one label; the officer can edit the product (LIMITS A7).
- No customer names are stored, by design: a decision is saved against a reference such as `KE-482913` (LIMITS E4).
- Old, four-country training data (2016–18). A-Global (2024) is the up-to-date cross-check, but its target includes mobile money, so the Kenya comparison is about drivers, not rates.
- The score is a ranking, not a probability. Calibration was not done.
- SHAP shows what the model relies on, not causes. A phone alone doesn't open an account.
- LightGBM beats the baseline only slightly. The data is the limit, not the algorithm.
- The fairness gaps by gender and location remain (§5).
- The Green Score uses only 3 survey items; `ge7b` and `ge8b` don't exist in these rounds.
- **Demo hosting:**
  - free tiers, so the API can cold-start; the app then falls back to local mode;
  - the decision log on Render is wiped by a redeploy;
  - the `GET /decisions?officer=` history is public in the demo.

## 9. Reproducibility

- `make check-data` checks the sha256 of every raw file against `artifacts/manifest.json`.
- `make pipeline` rebuilds Model A Africa and the cohorts. `make global`, `make green` and `make countries` rebuild the rest.
- `make verify` reruns training in a temp folder and must reproduce the committed artifacts byte for byte.
- `pytest` covers the API contract, data policy, artifact hashes and allow-list, fairness, the models, the LLM guardrail and the UI.
- Seed 42. Pinned versions in `requirements.txt`. The manifest records the library versions each model was saved with, and `/health` reports any mismatch.
