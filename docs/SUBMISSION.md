# GreenLend Copilot: submission text

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Team 240

---

## Project name

**GreenLend Copilot**

## One-line problem

Loan officers in emerging markets can't tell which unbanked people are ready for a first financial product, or where green lending should start, and the tools they have give scores without reasons.

---

## Project description

GreenLend Copilot is an AI assistant for loan officers like Amina in Nairobi. It answers two questions every week: whom to approach first, and where to launch green credit.

For **inclusion**, a LightGBM model trained on 23,524 survey answers from Kenya, Rwanda, Tanzania and Uganda gives each person an inclusion score from 0 to 100. The score is compared with the "bankable bar" of their own country. SHAP turns it into plain sentences: the three signals that raise the score, the three that lower it, and a suggested first product such as a mobile-money wallet or a micro-loan. Amina accepts, edits or rejects every suggestion. Across the survey, **7% of the unbanked (1,406 people) look as bankable as a typical account holder**. They are grouped into 81 outreach segments.

For **green lending**, we score 3,300 real firms from World Bank Enterprise Surveys on a Finance Gap × Green Practice matrix. **23% of firms are a priority for green credit**, ranging from 45% in Tanzania to 14% in Rwanda. A Country Lens clusters 35 Sub-Saharan countries and points to Tanzania as the next market.

Gender is never a model input. We use it only to audit fairness, and we publish the gaps that remain. The same pipeline already runs on Global Findex 2025 for 140 economies.

---

## Methodology / project brief

GreenLend Copilot ranks unbanked adults and small firms for a fintech loan officer on two axes: how ready they are for formal finance, and how green their practices are. Every score is explained, audited for fairness and shown only as groups of 20 or more.

### 1. Data (publicly available; microdata needs free registration; none redistributed)

| Source | Size | Used for |
|---|---|---|
| Zindi *Financial Inclusion in Africa* (2016–18) | 23,524 adults, 4 countries, 14.1% have a bank account | Main model (A-Africa) |
| World Bank Global Findex 2025 microdata | 144,090 adults, 140 economies, survey-weighted; "account" includes mobile money | Global model (A-Global), scale check |
| World Bank Enterprise Surveys microdata (2023 and 2025 rounds) | 3,300 firms in Kenya, Uganda, Ghana, Rwanda, Tanzania | Finance Gap × Green matrix |
| Findex 2025 country-level data + IMF Financial Access Survey | 35 Sub-Saharan countries | Country Lens |

The data is validated with Pandera schemas. Missing, "don't know" and refused answers get their own level. No raw or row-level data is committed: a test enforces that every published table is an aggregate of at least 20 people or firms and carries a `data_source` column.

### 2. Inclusion model (who to approach)
- **Target:** has a bank account. Features: country, rural/urban, phone access, household role, marital status, education, job type, age, household size. **Gender is excluded** and kept only for the audit.
- **Validation:** 20% stratified hold-out, plus 5-fold cross-validation. Logistic regression is the baseline; LightGBM is the challenger.
- **Model choice:** we pick the winner by PR-AUC, because accuracy is misleading at a 14% base rate.
- **Result (hold-out):**
  - LightGBM: PR-AUC **0.547** (3.9× random), ROC-AUC **0.846**.
  - Baseline: PR-AUC 0.531.
  - LightGBM wins in 5 of 5 folds, by a small margin: +0.012 PR-AUC in CV and +0.017 on the hold-out (paired bootstrap 95% CI −0.002 to +0.035).
- **Operating point:** the "bankable bar" is the median out-of-fold score of account holders **in the person's own country**. Someone above the bar looks as ready as a typical account holder there. The share of the unbanked above the bar (X%) is **7.0%**. It ranges from 1% to 26% with a stricter or looser bar.
- **Explanations:**
  - SHAP TreeExplainer values are summed per original feature. With the base value, they add up exactly to the model's raw (log-odds) output.
  - The top 3 positive and top 3 negative signals are written as "signals that raise / lower the score", never "because".
  - A transparent rule suggests the first product (job before phone).
  - An optional LLM can rephrase the text. It has a 3-second limit and a guardrail that keeps the score and product, and the template is shown if it fails. It is **off in the demo**: every explanation shown is the template.

### 3. Fairness audit
- **Measure:** recall at the bar (the share of real account holders the model recognises), by gender, location and country.
- **Country gap:** a bar per country cut it from **28.7 to 3.2 points**.
- **Gaps that remain** (hold-out): gender 11.6 pts and rural/urban 27.4 pts. They exist inside each country. With out-of-fold scores on all labelled rows:
  - the gender gap is 4–14 pts in every country;
  - the rural gap is 32–43 pts in Kenya, Rwanda and Uganda; Tanzania's urban/rural label looks inverted.

  So a bar per country can't remove them, and we show them openly.
- **In the product:**
  - Officers can rank rural segments on their own (Rural filter), so rural applicants aren't crowded out by urban ones.
  - The app shows groups of at least 20 people, never individuals.
  - A person makes every decision.

### 4. Green lending matrix (where to lend green)
- **Per firm**, survey-weighted:
  - **Finance Gap Score:** finance as an obstacle, no credit, rejected, self-financed.
  - **Green Score:** monitors CO₂, energy-management measures, electricity intensity.
- **Quadrant:** each country counts equally in the pooled medians. Firms above both medians are "Priority for green lending".
- **Y% = 23.2%**, and robust:
  - changing any weight by ±20% moves at most 1.9% of firms to another quadrant;
  - equal weights give 21.3%;
  - PCA agrees with the weights.

### 5. Country Lens
- **Clustering:** k-means (k chosen by silhouette, k = 4) on account ownership, mobile money, gender gap, bank branches, ATMs and mobile-money agents for 35 countries.
- **Where next:** a country in a mobile-led cluster with the most green-priority firms. The answer is **Tanzania**.

### 6. Scale check: Global Findex 2025
- The same pipeline, survey-weighted, on 140 economies. Hold-out results:
  - ROC-AUC **0.877**;
  - PR-AUC **0.945**, against a base rate of 71% (accounts are far more common here).
- **Kenya, then and now:**
  - In 2016–18, a mobile phone was the strongest signal of having a bank account.
  - In 2024, about 90% of Kenyan adults have an account (Findex counts mobile money), and work, education and income decide who is still left out.
  - The targets differ, so this is a comparison of drivers, not of rates.
- It is served by the same API (`"model": "global"`, plus `GET /economies` for 140 economies), with a bar per economy computed the same way as for Africa.

### 7. Product and engineering
- **Train offline, serve online:**
  - Training writes versioned artifacts with a manifest of sha256 hashes and library versions.
  - `make verify` reproduces them exactly (after downloading the source data).
- **One service, two doors:**
  - A FastAPI on Render serves `/score`, `/explain` (Africa or `"model": "global"`), `/economies`, `/cohorts`, `/presets`, `/decisions` and `/health`.
  - A Streamlit app runs on phones. If the API is asleep, it falls back to the same service in-process.
- **Tests:** 296 automated tests cover the API contract, data policy, artifact hashes, fairness and the UI.

### 8. Limits we state openly
- The model predicts **adoption, not creditworthiness**.
- The score is a **ranking, not a probability**.
- The training survey is from 2016–18.
- Tanzania's urban/rural label looks inverted, so it is never given as a reason.
- The Green Score is a proxy built from 3 survey items.
- Fairness gaps remain: 11.6 pts by gender and 27.4 pts rural/urban. The largest is for rural women: recall 28% vs 65% for urban men.
- The Findex model uses a broader target (any account, including mobile money) and a different feature set.
