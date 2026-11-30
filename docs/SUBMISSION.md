# GreenLend Copilot: submission text

10Alytics Global Hackathon 2026 · Track 2 (Finance) · Team 240

| | Link |
|---|---|
| Live app | https://10alytics-greenlend-1.streamlit.app |
| Live API | https://greenlend-api.onrender.com (docs at `/docs`) |
| Code | https://github.com/240-greenlend/10alytics-greenlend (README, MODEL_CARD.md, docs/LIMITS.md) |
| Demo video | _add link_ |
| Slides | _add link_ |

---

## Project name

**GreenLend Copilot**

## One-line problem

Loan officers in emerging markets can't tell which unbanked people are ready for a first financial product, or where green lending should start, and the tools they have give scores without reasons.

---

## Project description (form text: 845 / 1,000 characters)

GreenLend Copilot helps loan officers in East Africa decide whom to approach first and where to start green lending. A LightGBM model trained on 23,524 survey answers from Kenya, Rwanda, Tanzania and Uganda gives each person an inclusion score from 0 to 100, compares it with their country's bankable bar, and explains it in plain words: the signals that raise or lower the score, and a first product to offer. The officer accepts, edits or rejects every suggestion. 7% of the unbanked (1,406 people) look as bankable as a typical account holder; they form 81 outreach groups. For green lending, 3,300 real firms from World Bank Enterprise Surveys sit on a Finance Gap × Green matrix: 23% are a priority, from 45% in Tanzania to 14% in Rwanda. Gender is never a model input: we use it only to audit fairness, and we publish the gaps that remain.

---

## Methodology / project brief (form text: 1386 / 1,500 characters)

Data: Zindi Financial Inclusion in Africa (23,524 adults), Global Findex 2025 (144,090 adults, 140 economies), World Bank Enterprise Surveys (3,300 firms), Findex country data and IMF FAS. Only aggregates of 20+ are published.
Model: logistic regression vs LightGBM; 20% hold-out and 5-fold CV; chosen by PR-AUC (14% base rate). LightGBM: PR-AUC 0.547 (baseline 0.531), ROC-AUC 0.846. Bankable bar = median out-of-fold score of account holders in each country. Gender is excluded.
Explanations: SHAP top 3 signals up and down, template text, rule-based first product. Claude rewrite: 3 s limit, guardrail, demo rewrites read by a person.
Fairness: recall at the bar by gender, location and country. A bar per country cut the country gap from 28.7 to 3.2 pts; gender (11.6) and rural (27.4) gaps remain, and we show them.
Green: survey-weighted Finance Gap and Green Scores per firm; 23.2% are a priority; ±20% on any weight moves at most 1.9% of firms. Country Lens: k-means (k = 4) on 35 countries; next market Tanzania.
Scale: same pipeline on Findex 2025, ROC-AUC 0.877. In Kenya the top signal moved from phone (2016–18) to work, education and income (2024).
Engineering: versioned artifacts reproduced by make verify; FastAPI and Streamlit with local fallback; 301 tests.
Limits: predicts adoption, not creditworthiness; the score ranks, it is not a probability; data from 2016–18.

---

## Other form answers

### Biggest technical challenge faced? (432 / 500 characters)

Making scores honest with messy survey data. Tanzania's urban/rural label looks inverted, job codes differ by country, and the data is from 2016–18. We didn't hand-fix it: we kept country as a feature, blocked misleading reasons, checked drivers against Findex 2024, and set a bar per country, which cut the country fairness gap from 29 to 3 points. The gender and rural gaps didn't close, so we publish them instead of hiding them.

### What winning means to the team? (384 / 500 characters)

Proof that responsible AI in finance can be practical, not just a slide: every score explained, audited for fairness and reproducible from public data, with a human making each decision. Winning would give us the push to test GreenLend with a real lender and their own customers, so the 7% of unbanked people who look ready, and the firms ready for green credit, actually get reached.

### What inspired this problem choice? (380 / 500 characters)

Lenders in emerging markets face two hard questions at once: who among the unbanked is ready for a first product, and where green credit should start. The tools they have give a number with no reason, so officers can't trust or defend them. We wanted one copilot that answers both with real data, explains every score in plain words, and leaves the final call to the loan officer.

### Team bio (246 / 250 characters)

Team 240, matched at the hackathon. Hà: models, SHAP explanations, service layer, LLM layer. Ramsey: FastAPI, Streamlit app, deployment, slides and video. Refilwe: Enterprise Surveys pipeline, green matrix, Country Lens. 18 merged PRs, 301 tests.

---

## Appendix: long versions (for the README / repo, not the form)

### Long project description (215 words)

GreenLend Copilot is an AI assistant for loan officers like Amina in Nairobi. It answers two questions every week: whom to approach first, and where to launch green credit.

For **inclusion**, a LightGBM model trained on 23,524 survey answers from Kenya, Rwanda, Tanzania and Uganda gives each person an inclusion score from 0 to 100. The score is compared with the "bankable bar" of their own country. SHAP turns it into plain sentences: the three signals that raise the score, the three that lower it, and a suggested first product such as a mobile-money wallet or a micro-loan. Amina accepts, edits or rejects every suggestion. Across the survey, **7% of the unbanked (1,406 people) look as bankable as a typical account holder**. They are grouped into 81 outreach segments.

For **green lending**, we score 3,300 real firms from World Bank Enterprise Surveys on a Finance Gap × Green Practice matrix. **23% of firms are a priority for green credit**, ranging from 45% in Tanzania to 14% in Rwanda. A Country Lens clusters 35 Sub-Saharan countries and points to Tanzania as the next market.

Gender is never a model input. We use it only to audit fairness, and we publish the gaps that remain. The same pipeline already runs on Global Findex 2025 for 140 economies.

### Long methodology

GreenLend Copilot ranks unbanked adults and small firms for a fintech loan officer on two axes: how ready they are for formal finance, and how green their practices are. Every score is explained, audited for fairness and shown only as groups of 20 or more.

#### 1. Data (publicly available; microdata needs free registration; none redistributed)

| Source | Size | Used for |
|---|---|---|
| Zindi *Financial Inclusion in Africa* (2016–18) | 23,524 adults, 4 countries, 14.1% have a bank account | Main model (A-Africa) |
| World Bank Global Findex 2025 microdata | 144,090 adults, 140 economies, survey-weighted; "account" includes mobile money | Global model (A-Global), scale check |
| World Bank Enterprise Surveys microdata (2023 and 2025 rounds) | 3,300 firms in Kenya, Uganda, Ghana, Rwanda, Tanzania | Finance Gap × Green matrix |
| Findex 2025 country-level data + IMF Financial Access Survey | 35 Sub-Saharan countries | Country Lens |

The data is validated with Pandera schemas. Missing, "don't know" and refused answers get their own level. No raw or row-level data is committed: a test enforces that every published table is an aggregate of at least 20 people or firms and carries a `data_source` column.

#### 2. Inclusion model (who to approach)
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
  - A Claude rewrite (**on in the demo**) rephrases the text.
    - It has a 3-second limit and a guardrail: it must keep the score and the product, and it can't use words like "probability", "%" or "because". Otherwise the template is shown.
    - The 5 sample customers and the top 10 groups use rewrites made ahead of time and **read by a person**: 3 of 15 were redone because they added advice or overstated how close a score was to the bar.
    - Any other profile gets a live rewrite, labelled "AI-written" in the app.
    - Only the template paragraph is sent, never a profile.

#### 3. Fairness audit
- **Measure:** recall at the bar (the share of real account holders the model recognises), by gender, location and country.
- **Country gap:** a bar per country cut it from **28.7 to 3.2 points**.
- **Gaps that remain** (hold-out): gender 11.6 pts and rural/urban 27.4 pts. They exist inside each country. With out-of-fold scores on all labelled rows:
  - the gender gap is 4–14 pts in every country;
  - the rural gap is 32–43 pts in Kenya, Rwanda and Uganda; Tanzania's urban/rural label looks inverted.

  So a bar per country can't remove them, and we show them openly.
- **In the product:**
  - Officers can rank rural segments on their own (Rural filter), so rural applicants aren't crowded out by urban ones.
  - The app shows groups of at least 20 people, never individuals.
  - A person makes every decision: Accept, Edit or Reject.
  - Each decision is logged with a subject id only. Custom profiles get a reference such as `KE-482913`, never a name.

#### 4. Green lending matrix (where to lend green)
- **Per firm**, survey-weighted:
  - **Finance Gap Score:** finance as an obstacle, no credit, rejected, self-financed.
  - **Green Score:** monitors CO₂, energy-management measures, electricity intensity.
- **Quadrant:** each country counts equally in the pooled medians. Firms above both medians are "Priority for green lending".
- **Y% = 23.2%**, and robust:
  - changing any weight by ±20% moves at most 1.9% of firms to another quadrant;
  - equal weights give 21.3%;
  - PCA agrees with the weights.

#### 5. Country Lens
- **Clustering:** k-means (k chosen by silhouette, k = 4) on account ownership, mobile money, gender gap, bank branches, ATMs and mobile-money agents for 35 countries.
- **Where next:** a country in a mobile-led cluster with the most green-priority firms. The answer is **Tanzania**.

#### 6. Scale check: Global Findex 2025
- The same pipeline, survey-weighted, on 140 economies. Hold-out results:
  - ROC-AUC **0.877**;
  - PR-AUC **0.945**, against a base rate of 71% (accounts are far more common here).
- **Kenya, then and now:**
  - In 2016–18, a mobile phone was the strongest signal of having a bank account.
  - In 2024, about 90% of Kenyan adults have an account (Findex counts mobile money), and work, education and income decide who is still left out.
  - The targets differ, so this is a comparison of drivers, not of rates.
- It is served by the same API (`"model": "global"`, plus `GET /economies` for 140 economies), with a bar per economy computed the same way as for Africa.

#### 7. Product and engineering
- **Train offline, serve online:**
  - Training writes versioned artifacts with a manifest of sha256 hashes and library versions.
  - `make verify` reproduces them exactly (after downloading the source data).
- **One service, two doors:**
  - A FastAPI on Render serves `/score`, `/explain` (Africa or `"model": "global"`), `/economies`, `/cohorts`, `/presets`, `/decisions` and `/health`.
  - A Streamlit app runs on phones. If the API is asleep, it falls back to the same service in-process.
  - The app has 4 pages: Home, Score a profile, Priority portfolio (with the fairness table and the green matrix), and Country Lens.
  - An officer's decision history comes back at sign-in.
- **Tests:** 301 automated tests cover the API contract, data policy, artifact hashes, fairness, the LLM guardrail and the UI.
- **Documentation:**
  - MODEL_CARD.md: intended use, data, metrics, fairness, limits;
  - docs/LIMITS.md: every limit with its evidence.

#### 8. Limits we state openly
- The model predicts **adoption, not creditworthiness**.
- The score is a **ranking, not a probability**.
- The training survey is from 2016–18.
- Tanzania's urban/rural label looks inverted, so it is never given as a reason.
- The Green Score is a proxy built from 3 survey items.
- Fairness gaps remain: 11.6 pts by gender and 27.4 pts rural/urban. The largest is for rural women: recall 28% vs 65% for urban men.
- The Findex model uses a broader target (any account, including mobile money) and a different feature set.
- The LLM guardrail checks words, not meaning. That is why the demo rewrites were read by a person.
- **Demo hosting (free tiers):**
  - sign-in is a name, not an account, so the decision history is visible to anyone using the same name; it never contains profiles;
  - a redeploy wipes the decision log;
  - production would add the bank's login and a proper database.
