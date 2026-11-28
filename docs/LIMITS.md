# GreenLend Copilot — Limits (pitch & Q&A notes)

For the presenter and anyone answering judges' questions. Each limit has:
- **what to say**
- **the evidence** (numbers we can show)
- **what we did about it**
- **a ready answer** if a judge pushes

`[after Step N]` marks numbers we fill in once that step runs.

> **Why we show limits at all:** judges score Technical Implementation on honesty ("honest metrics, not accuracy"). Naming limits with evidence shows we checked the data and didn't just run a model.

---

## The 30-second version (limits slide)

1. **We predict who is likely to *adopt* formal finance, not who is creditworthy.** The score ranks people; it is not a probability of repayment.
2. **The training data is a 2016–18 survey of four East African countries.** Some fields are coded differently by country. We found and documented this; we didn't hide it.
3. **There is a real gender gap in the data.** Gender is not a model input, but we audit every output by gender, and a human makes every decision.
4. **The Green Score is a transparent proxy**, built from country-level survey data until firm-level data is approved.

**Scale path:** the same pipeline already runs on Global Findex 2025 (140 economies, 2024 data).

---

## A. Data limits

### A1. Old, four-country training data
- **Say:** "Our main model learns from Zindi's survey of Kenya (2018), Rwanda (2016), Tanzania (2017) and Uganda (2018)."
- **Evidence:**
  - 23,524 respondents; 14.1% have a bank account.
  - Kenya 25.1%, Rwanda 11.5%, Tanzania 9.2%, Uganda 8.6%.
- **What we did:**
  - Trained a second model on **Global Findex 2025** (144,090 respondents, 140 economies, 2024 data).
  - Compared what drives the score in Kenya under both models `[after Step 13]`.
- **If asked "Isn't 2018 data out of date?":** "Yes. Account ownership has risen since then, so we don't present the old rates as today's. We use this data to learn *which factors* drive inclusion, and we check those factors against 2024 Findex data. Note that Rwanda isn't in Findex 2025, so that cross-check covers Kenya, Tanzania and Uganda."

### A2. Tanzania's urban/rural label looks inverted
- **Say:** "In Tanzania, the 'urban' label behaves like 'rural' everywhere else."
- **Evidence:**

  | Tanzania | "Urban" | "Rural" | Pattern elsewhere |
  |---|---|---|---|
  | Has a bank account | 4.8% | 20.7% | Urban higher in KE, RW, UG |
  | Post-primary education | 13% | 36% | Urban higher |
  | Has a phone | 52% | 79% | Urban higher |
  | Formal job | 3% | 13% | Urban higher |
  | Share of sample | 73% labelled urban | | 14–42% elsewhere |

  Chart: `docs/eda_account_by_country_location.png`.
- **What we did:**
  - We did **not** hand-fix the data; we can't confirm the swap from the source.
  - `country` stays a model feature, so the tree model learns country-specific patterns.
  - Explanations never cite "rural/urban" as a reason for Tanzanian profiles.
  - Documented in MODEL_CARD.
- **If asked "Why not just flip it?":** "Because that would be our guess, not the data. We kept the raw values, made the model robust to it, and stopped it from leaking into the explanations an officer reads."

### A3. Job categories differ by country
- **Say:** "The job question was coded differently in each national survey."
- **Evidence:**
  - Tanzania and Uganda have **no** "Farming and Fishing" and no "Formally employed Government".
  - "Self employed" is 52–57% there, likely absorbing farmers.
  - Uganda has no "Informally employed", and 27% "Other Income".
- **What we did:**
  - Cohorts are built **within** each country, so categories are compared like for like.
  - The product rule "self-employed → micro-loan" covers farmers coded as self-employed (Tanzania and Uganda have no "Farming" code), so they get a micro-loan rather than an agri input loan.
  - The Findex harmonisation uses a per-country job map.
- **If asked:** "We treat job type as meaningful *within* a country, not across countries."

### A4. Country is mixed up with survey year
- **Say:** "Each country was surveyed in a different year, so 'country' also carries time effects."
- **What we did:** We don't claim cross-country differences are caused by country policy, and we drop `year` as a feature because it duplicates `country`.

### A5. Small categories
- **Evidence:** Education "Other/Don't know" has n = 35; marital "Don't know" has n = 8.
- **What we did:** Rare levels are grouped as "infrequent" in the encoder, and cohorts with fewer than 20 people are suppressed.

---

## B. Model limits

### B1. Adoption, not creditworthiness
- **Say:** "The model answers 'who looks like people who already use formal finance?', not 'who will repay a loan?'"
- **What we did:**
  - We use the wording "**underserved but likely to adopt**" everywhere.
  - The suggested products are entry products: salary account, agri input loan, micro-loan, mobile-money wallet, group savings. The rule checks job before phone, so a salaried nurse with a phone gets a salary account.
  - A credit decision still needs the lender's own underwriting.
- **If asked "So you can't use this for lending?":** "It's for *outreach*: deciding which customer segments to approach first and with which entry product. Underwriting stays with the lender."

### B2. The score is a ranking, not a probability
- **Say:** "We show an *Inclusion score* from 0 to 100, used for ranking."
- **Why:** class weighting (needed because only 14% have accounts) pushes scores upward. A score of 70 does not mean a 70% chance.
- **Evidence:** calibration table in `metrics.json` (mean score vs the actual account rate per score bin) `[after Step 5]`.
- **What we did:**
  - Named it `inclusion_score` everywhere, with the caption "for ranking, not a probability".
  - Calibration (`CalibratedClassifierCV`) is an optional upgrade `[if done]`.

### B3. Correlation, not cause
- **Say:** "The model finds patterns, not causes. Giving someone a phone doesn't by itself open a bank account."
- **What we did:** Explanations are worded as "the profile looks like…", not "because of…". Suggested products are a starting point for a conversation.

### B4. One threshold, chosen on purpose
- **Say:** "Someone 'looks bankable' if their score is at least the median score of people who already have an account."
- **Evidence:** `bankable_bar = [after Step 5]`.
- **Why it matters:** X% ("share of the unbanked who look bankable") isn't fixed by construction, unlike "top 10%". The same threshold drives the segment label, the cohorts, X% and the fairness table.
- **If asked "Why the median?":** "It's a plain-language bar: 'at least as bankable as a typical account holder'. We also report the F1-optimal threshold for reference."

### B5. Metrics
- **Say:** "We report PR-AUC and recall at the top 10%, not accuracy. Predicting 'no account' for everyone already scores 86% accuracy."
- **Evidence:** PR-AUC `[after Step 5]` vs base rate 0.141; ROC-AUC `[ ]`; recall@10% `[ ]`; LogReg baseline vs LightGBM `[ ]`.

---

## C. Fairness

### C1. Gender gap in the data
- **Say:** "Women in this data are much less likely to have an account, at every education level."
- **Evidence:**
  - Men 19.0%, women 10.7%: a gap of 8.3 points.
  - Secondary education: men 28.1% vs women 19.0%.
  - Tertiary: men 55.6% vs women 46.5%.
- **What we did:**
  - **Gender is not a model input.** It is used only to audit.
  - **Enforced in code, twice:** the API rejects any request carrying gender (422), and the core service strips it even if a caller skips the API. Say: "Gender is blocked at the API and stripped in the core. We only use it to audit fairness."
  - Fairness table at the operating point (`bankable_bar`): recall, precision and flag rate by gender, urban/rural, and gender × location `[after Step 5]`.
  - We flag any recall gap above 10 points.
- **Honest caveat:** removing gender doesn't remove bias. Proxies remain: `relationship_with_head` (spouses 10.7% vs heads of household 17.7%) and `marital_status`. That's why we *measure* outcomes by gender rather than assume fairness.
- **If asked "Will this reinforce the gap?":**
  - "That's the risk we test for. The audit shows `[after Step 5]`."
  - "A human approves every suggestion."
  - "Because the model targets *adoption*, it can be used deliberately to reach women's segments that look bankable but are unbanked."

### C2. Human in the loop
- **Say:** "Amina accepts, edits or rejects every suggestion; the AI never decides."
- **Limit:** on the free hosting tier the decision log isn't permanent. The demo offers a CSV download; production would use a proper database.

---

## D. Green Potential (component B)

### D1. Firm-level data pending
- **Say:** "Enterprise Surveys firm microdata needs approval. Until it arrives, we use published country-level indicators."
- **What we did:**
  - The 2×2 matrix plots **countries**, not firms.
  - Message: "countries with many credit-constrained firms that already show green practices are where to launch green lending first."
  - The **Y%** figure comes from this real country-level data.

### D2. The Green Score is a proxy
- **Say:** "It's a transparent proxy, not a certified environmental rating."
- **What we did:**
  - Published the formula and weights (PLAN.md §2.5).
  - PCA check, ±20% weight sensitivity (share of rows that change quadrant), and Y% under equal weights `[after Step 12]`.
- **If asked "Isn't the Green Score made up?":** "The weights are ours, so we publish them and show the result barely moves when we change them by 20%: `[x]%` of countries change quadrant."

### D3. Synthetic firm demo
- **Say:** "The firm-level view uses a clearly labelled synthetic sample that follows the real survey schema. It only proves the pipeline is ready for real data."
- **What we did:**
  - A banner on screen and `data_source = synthetic_sample` in every API response.
  - **Never used for any statistic**, slide number or voting claim.

---

## E. Product & privacy

### E1. Segments, not individuals
- **Say:** "Loan officers pick customer *segments* for outreach campaigns. They don't call individual survey respondents."
- **What we did:**
  - The deployed app shows cohorts (country × location × phone × job), each with at least 20 people.
  - The per-person list stays local and appears only in the demo video.
  - No raw or row-level data is in the public repo. `tests/test_data_policy.py` enforces this.
- **If asked "Can Amina see individual customers?":** "In production, yes: she'd score *her own* customers through the API, as in the 'Score a Profile' screen. The survey data is only for training."

### E2. Template explanations
- **Say:** "Explanations come from the model's SHAP values turned into sentences by a template. An optional AI rewrite only rephrases them."
- **Limit:** the wording is simple. Without the LLM it can sound repetitive, but it never invents a reason that isn't in the SHAP output.

---

## Words to avoid on stage

| Don't say | Say instead |
|---|---|
| "probability of getting a loan", "70% chance" | "inclusion score of 70 out of 100, for ranking" |
| "creditworthy", "eligible for credit" | "likely to adopt formal finance" |
| "the model is fair" | "we audit outcomes by gender and location; here's the gap" |
| "green-certified firms" | "firms/countries with stronger green practices (proxy score)" |
| "real firm data" (for B-3) | "synthetic sample following the real schema" |
| "accuracy of 86%+" | "PR-AUC of X vs a 14% base rate" |
