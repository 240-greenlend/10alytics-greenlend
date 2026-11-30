# GreenLend Copilot — Limits (pitch & Q&A notes)

For the presenter and anyone answering judges' questions. Each limit has:
- **what to say**
- **the evidence** (numbers we can show)
- **what we did about it**
- **a ready answer** if a judge pushes

Every number below comes from a committed artifact (`artifacts/metrics.json`, `metrics_global.json`, `green_checks.json`, `country_clusters.json`) and is reproduced by `make verify`. Last checked 2026-11-30.

> **Why we show limits at all:** judges score Technical Implementation on honesty ("honest metrics, not accuracy"). Naming limits with evidence shows we checked the data and didn't just run a model.

---

## The 30-second version (limits slide)

1. **We predict who is likely to *adopt* formal finance, not who is creditworthy.** The score ranks people; it is not a probability of repayment.
2. **The training data is a 2016–18 survey of four East African countries.** Some fields are coded differently by country. We found and documented this; we didn't hide it.
3. **There is a real gender gap in the data.** Gender is not a model input, but we audit every output by gender, and a human makes every decision. A bar per country closed the country gap (29 → 3 pts) but not the gender or rural gaps; rural women are still recognised least well.
4. **LightGBM beats the simple baseline consistently, but only slightly** (+0.017 PR-AUC; the 95% CI includes 0).
5. **X% depends on the bar:** 7% of the unbanked at the median bar, between 1% (strict) and 26% (lenient).
6. **The Green Score is a transparent proxy** built from only 3 survey items (CO₂ monitoring, energy management, electricity intensity) for 3,300 real firms in 5 African countries. It is not an environmental rating. Changing any weight by ±20% moves at most 1.9% of firms.

7. **The AI only rephrases, and a person read every demo rewrite.** A guardrail keeps the score and the product; 3 of the 15 demo rewrites still broke our rules and were redone. In the demo, sign-in is just a name and the decision history is public: it holds subject ids and decisions, never profiles.

**Scale path:** the same pipeline already runs on Global Findex 2025 (140 economies, 2024 data), served by the same API (`"model": "global"`).

---

## A. Data limits

### A1. Old, four-country training data
- **Say:** "Our main model learns from Zindi's survey of Kenya (2018), Rwanda (2016), Tanzania (2017) and Uganda (2018)."
- **Evidence:**
  - 23,524 respondents; 14.1% have a bank account.
  - Kenya 25.1%, Rwanda 11.5%, Tanzania 9.2%, Uganda 8.6%.
- **What we did:**
  - Trained a second model on **Global Findex 2025** (144,090 respondents, 140 economies, 2024 data).
  - Compared what drives the score in Kenya under both models (A6, `docs/kenya_driver_comparison.png`).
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
  - Documented here, in the README and in the model card.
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

### A6. A-Global (Findex 2024) is a different, coarser model
- **Say:** "A second model trained on 144,000 adults in 140 economies shows the approach scales, but it uses fewer, coarser features."
- **Evidence** (`artifacts/metrics_global.json`):
  - weighted hold-out ROC-AUC 0.877, Kenya 0.80;
  - features: phone, education (3 levels), in/out of the workforce, income quintile, rural/urban, age, economy.
- **Limits:**
  - the account rate is 71% globally and 90% in Kenya, so "inclusion likelihood" there means "who is still left out";
  - recall@10% is uninformative at that base rate;
  - Rwanda is not in Findex 2025;
  - the phone and urbanicity codes were confirmed from the data, because the file has no labels.
- **Serving:** A-Global can be called through the same API (`/score` with `model: "global"`, contract §3.1). It has its own bar per economy (weighted median out-of-fold score of account holders: Kenya 0.876 · Tanzania 0.459 · Uganda 0.657). The app's screens still use Model A Africa only; A-Global is the scale path, not the demo.
- **Products:** Findex has only "in / out of the workforce", not a job type, so A-Global can't suggest a salary account or an agri loan. It suggests a micro-loan, a mobile-money wallet or group savings.
- **Kenya comparison** (`docs/kenya_driver_comparison.png`): in 2016–18 the phone was the biggest driver (27%). In 2024 work (28%), education (24%) and income (16%) lead, and the phone falls to 18%. The two surveys and models differ, so say "the drivers shifted", not "phones matter less".

### A5. Small categories
- **Evidence:** Education "Other/Don't know" has n = 35; marital "Don't know" has n = 8.
- **What we did:** Rare levels are grouped as "infrequent" in the encoder, and cohorts with fewer than 20 people are suppressed.

---

### A7. One job per person, but real livelihoods are mixed
- **Say:** "The survey records one job type per person. Real people often combine farming, trading, casual work and money from family, so the model sees only part of their income."
- **Evidence:**
  - Zindi's `job_type` is a single answer: *"Type of job interviewee has"*, one of 10 categories. There is no field for a second income source, for amounts or for how regular the income is.
  - The catch-all categories are large where a single answer fits worst: Uganda has 27% "Other Income" and 12% "No Income"; Tanzania and Uganda have 52–57% "Self employed" and no "Farming" code (A3).
  - A-Global (Findex) is even coarser: only in / out of the workforce, plus a household income quintile.
- **Effect:**
  - The score and the reasons use one income label. Someone who farms *and* runs a stall is scored as one or the other.
  - The product rule picks the first product from that one label (job before phone), so a mixed earner may get a product that fits only half their life.
- **What we did:**
  - The product is a **suggestion**: Amina can **Edit** it before accepting, and the edit is logged.
  - The Score page says so under the buttons: *"Product is based on the main job; use Edit if the person has other income."*
  - Explanations say "signals", never "because", so a single label is not presented as the whole story.
- **What would fix it:** data on several income sources, or on cash flow (e.g. mobile-money transactions, with consent). This is the "add mobile-money usage data" next step.
- **If asked "Don't people have more than one income?":** "Yes, and the survey asks for only one. We treat the job label as a strong signal, not a full picture, and the officer can change the product. Cash-flow data from mobile money is the next step."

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
- **Evidence** (hold-out, `metrics.json → calibration_bins`): the score is inflated.

  | Mean score in bin | 0.17 | 0.27 | 0.37 | 0.51 | 0.70 | 0.90 |
  |---|---|---|---|---|---|---|
  | Actual account rate | 6.8% | 6.2% | 10.4% | 19.1% | 29.4% | 59.2% |

  A score of 90 means about a 59% account rate, not 90%. The ranking still holds: the rate rises at the top.
- **What we did:**
  - Named it `inclusion_score` everywhere, with the caption "for ranking, not a probability".
  - Calibration (`CalibratedClassifierCV`) is **not done**. It is an upgrade path; until then the UI never says "probability" or "%" next to a score.

### B3. Correlation, not cause
- **Say:** "The model finds patterns, not causes. Giving someone a phone doesn't by itself open a bank account."
- **What we did:** Explanations are worded as "the profile looks like…", not "because of…". Suggested products are a starting point for a conversation.

### B4. One bar per country, chosen on purpose
- **Say:** "Someone 'looks bankable' if their score is at least the median score of people who already have an account **in their own country**."
- **Evidence** (`metrics.json → bankable_bar_by_country`, median OOF score of account holders): Kenya 0.824 · Rwanda 0.604 · Tanzania 0.756 · Uganda 0.681. The overall median, 0.754, is kept for reference.
- **Why per country** (team decision 2026-11-28): with one overall bar, the model missed far more bankable people in low-inclusion countries (country recall gap 28.7 pts). A per-country bar compares people with their own country's account holders. See C2.
- **Why it matters:** X% ("share of the unbanked who look bankable") isn't fixed by construction, unlike "top 10%". The same bars drive the segment label, the cohorts, X% and the fairness table.
- **If asked "Why the median?":** "It's a plain-language bar: 'at least as bankable as a typical account holder in your country'. We also show X% at the 25th and 75th percentile (B5). The F1-optimal threshold is reported for reference only."
- **If asked "Isn't a different bar per country unfair?":** "Country is a market, not a protected attribute. A bank works in one market, so it compares people with that market's account holders. Gender is never used for the bar or the score."

### B5. X% depends on how strict the bar is
- **Say:** "At the median bar, **7%** of the unbanked look as bankable as a typical account holder in their country. With a looser bar (25th percentile of account holders) that rises to about **26%**. With a stricter bar (75th percentile) it falls to about **1%**."
- **Evidence** (`metrics.json → bar_sensitivity` on the hold-out; `priority.x_pct_sensitivity` out-of-fold on all 20,212 unbanked):

  | Bar (percentile of account holders' scores, per country) | Hold-out X% | OOF X% (people) | Recall | Precision | Flag rate |
  |---|---|---|---|---|---|
  | p25: lenient | 26.6% | 25.7% (5,185) | 75.1% | 31.6% | 33.4% |
  | **p50: deployed** | **7.0%** | **7.0% (1,406)** | 48.6% | 53.2% | 12.9% |
  | p75: strict | 1.3% | 1.4% (275) | 23.3% | 74.0% | 4.4% |

- **Story:** "From 1 in 100 to 1 in 4 of the unbanked, depending on how strict the bank wants to be. We default to the median: 'at least as bankable as a typical account holder'."
- **Trade-off:** a looser bar reaches more people (recall 75%) but each contact is less likely to convert (precision 32%).

### B6. Metrics
- **Say:** "We report PR-AUC and recall at the top 10%, not accuracy. Predicting 'no account' for everyone already scores 86% accuracy."
- **Evidence** (hold-out, 4,705 people):

  | | LightGBM (deployed) | LogReg baseline | Random |
  |---|---|---|---|
  | PR-AUC | **0.547** (3.9× random) | 0.531 | 0.141 |
  | ROC-AUC | 0.846 | 0.837 | 0.5 |
  | recall@top-10% | 0.421 | 0.432 | 0.10 |

### B7. LightGBM is only slightly better than the baseline
- **Say:** "Our boosted model beats the simple baseline consistently, but only by a little. The data, not the algorithm, is the limit."
- **Evidence** (`metrics.json → model_comparison`):
  - CV PR-AUC: better in **5 of 5 folds**, by +0.012 on average, about one standard deviation (±0.011).
  - Hold-out PR-AUC: **+0.017**, paired bootstrap 95% CI **[−0.002, +0.035]**. The interval just includes 0; 96.5% of bootstrap draws favour LightGBM.
  - Hold-out recall@10%: **−0.011**, CI [−0.032, +0.013]: a tie.
- **Why we still deploy LightGBM:**
  - It is better in every fold, not just on average.
  - It learns country-specific patterns (job codings differ by country, A3).
  - SHAP `TreeExplainer` gives exact, fast explanations for it.
- **If asked "Why not just logistic regression?":** "It would be a fine choice, within 0.02 PR-AUC. We picked the model that wins consistently and report the gap honestly instead of overselling it."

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
  - Fairness table at the operating point (the per-country bar): recall, precision and flag rate by gender, urban/rural, country and gender × location. See C2.
  - We flag any recall gap above 10 points.
- **Honest caveat:** removing gender doesn't remove bias. Proxies remain: `relationship_with_head` (spouses 10.7% vs heads of household 17.7%) and `marital_status`. That's why we *measure* outcomes by gender rather than assume fairness.
- **If asked "Will this reinforce the gap?":**
  - "That's the risk we test for. The audit shows the model recognises bankable rural women less well: recall 28% vs 65% for urban men. We report it, and the Rural filter lets Amina rank rural groups on their own so they aren't crowded out by urban ones."
  - "A human approves every suggestion."
  - "Because the model targets *adoption*, it can be used deliberately to reach women's segments that look bankable but are unbanked."

### C2. Fairness table (slide "Fairness" + MODEL_CARD)
- **Question:** does switching from one global bar to a bar per country close the recall gaps?
- **Metric:** **recall** at the operating point = share of real account holders the model flags as bankable. Lower recall = the model is worse at recognising bankable people in that group. Hold-out, 4,705 people; a gap above 10 pts is flagged ⚠.
- **Source:** `metrics.json → fairness_at_global_bar`, `fairness_at_bankable_bar`, `fairness_comparison`.

| Group | Account holders | Recall: one global bar | Recall: bar per country | Change (pts) |
|---|---|---|---|---|
| Female | 279 | 39.8% | 41.9% | +2.1 |
| Male | 383 | 51.7% | 53.5% | +1.8 |
| **Gender gap** | | **11.9 ⚠** | **11.6 ⚠** | −0.3 |
| Rural | 340 | 32.4% | 35.3% | +2.9 |
| Urban | 322 | 61.8% | 62.7% | +0.9 |
| **Location gap** | | **29.4 ⚠** | **27.4 ⚠** | −2.0 |
| Kenya | 304 | 58.6% | 50.0% | −8.6 |
| Rwanda | 201 | 29.9% | 46.8% | +16.9 |
| Tanzania | 121 | 47.9% | 47.9% | 0.0 |
| Uganda | 36 | 36.1% | 50.0% | +13.9 |
| **Country gap** | | **28.7 ⚠** | **3.2 ✅** | −25.5 |
| Female · Rural | 153 | 26.8% | 28.1% | +1.3 |
| Female · Urban | 126 | 55.6% | 58.7% | +3.1 |
| Male · Rural | 187 | 36.9% | 41.2% | +4.3 |
| Male · Urban | 196 | 65.8% | 65.3% | −0.5 |
| **Gender × location gap** | | **39.0 ⚠** | **37.2 ⚠** | −1.8 |
| *Overall X% / precision* | | *6.0% / 56.1%* | *7.0% / 53.2%* | |

- **Say (slide "Fairness"):**
  1. "A bar per country **closes the country gap**: from 29 to 3 points."
  2. "It **does not close the gender or urban/rural gaps**: 12 → 12 and 29 → 27 points. Those gaps exist *inside* each country, so a country-level fix can't remove them."
  3. "Rural women remain the group the model recognises least well: recall 28% vs 65% for urban men. We show this rather than hide it."
  4. "Cost of the change: precision falls from 56% to 53%."
- **Why the gaps remain:** gender is not an input, but the model leans on formal jobs, education and urban location, which rural women have less of (EDA §5; proxies in C1).
- **What we do in the product:** the portfolio's Rural filter lets Amina rank rural segments on their own, so rural applicants aren't crowded out by urban ones. Cohorts have no gender column (gender is never used to select people), so there is no "rural women" filter.
- **Gaps inside each country** (out-of-fold scores, all 3,312 account holders):
  - the gender gap is 4–14 pts in every country (Rwanda 4.1, Tanzania 5.1, Kenya 8.9, Uganda 13.7);
  - the rural gap is 32–43 pts in Kenya, Rwanda and Uganda; Tanzania is reversed (−13.9) because of its inverted label, A2.
- **Next options** (each needs an explicit team decision; none implemented):
  - a bar per country × location;
  - reweighting the training data;
  - reporting recall by segment in the monthly review.
  Group-specific bars by **gender** are ruled out: gender is never used to decide.
- **Small groups:** Uganda has 36 account holders in the hold-out, so its recall moves about ±8 pts with 3 people. Treat country numbers as indicative.
- **Bar sensitivity of the gaps** (B5): at p25 the gaps are gender 13.3 / location 17.1 / gender × location 30.5 pts; at p75 they are 7.4 / 15.8 / 21.3. The location gap stays above 10 pts at every bar.

### C3. Human in the loop
- **Say:** "Amina accepts, edits or rejects every suggestion; the AI never decides."
- **What is logged:** subject id, decision, edited text, officer name, model version and time. **Never a profile.**
  - A sample customer is logged as `preset-wanjiru`.
  - A custom profile is logged as `custom-<reference>`. The reference is typed by the officer (letters, digits and dashes, at least one digit, so a plain name is rejected), or generated, e.g. `KE-482913`.
- **Limit:** the reference check blocks names, but not every identifier. An officer could still type a national ID or a phone number. The help text says "not the customer's name"; production would issue references from the bank's own system.
- **Limit:** on the free hosting tier the decision log isn't permanent (E3). The demo also offers a CSV download; production would use a proper database.

---

## D. Green Potential (component B)

### D1. Firm data is real, but thin on green items
- **Say:** "Component B uses real Enterprise Surveys microdata: 3,300 firms in Kenya, Uganda, Ghana, Rwanda and Tanzania. The survey simply asks few questions about green practices."
- **Evidence** (`artifacts/green_checks.json`):
  - 3,300 firms scored; 47 dropped because they answered too few items.
  - Only two green questions exist in these rounds: `ge7` (monitors CO₂ emissions) and `ge8d` (energy-management measures). `ge3` (weather damage) is a risk flag, not a practice, and is not used.
  - Electricity intensity (electricity cost ÷ sales) covers 85–99% of firms per country (Tanzania lowest at 84.5%).
- **What we did:**
  - The deployed app shows **countries**, not firms: `green_matrix_country.parquet` holds weighted country shares only. Per-firm scores stay local (data licence).
  - Every country counts equally in the pooled medians, so Kenya's 1,024 firms don't set the bar for everyone.
- **If asked "Is this real firm data?":** "Yes, World Bank Enterprise Surveys microdata. Only country-level aggregates leave our laptops."

### D2. The Green Score is a proxy from 3 items
- **Say:** "It's a transparent proxy, not a certified environmental rating."
- **Formula** (PLAN.md §2.5):
  - **Green Score** = 0.35 CO₂ monitoring + 0.35 energy management + 0.30 electricity intensity. Electricity intensity is a percentile within country × sector, inverted, so lower intensity scores higher.
  - **Finance Gap** = 0.35 finance as an obstacle + 0.25 no credit + 0.25 rejected + 0.15 self-financed.
  - "Priority for green lending" = above the pooled median on **both** (Finance Gap > 0.50 and Green Score > 0.21).
- **Not available:** `ge7b` (CO₂ target) and `ge8b` (climate measures) are not in these survey rounds, so the score can't reward targets or adaptation.
- **Checks** (`green_checks.json`):

  | Check | Result |
  |---|---|
  | PCA on the 3 items | PC1 loads 0.70 / 0.70 / 0.15 (50% of variance): agrees with giving the two practice items the most weight |
  | Change any weight by ±20% | at most **1.9%** of firms change quadrant |
  | Equal weights instead | Y% = 21.3% (vs 23.2%) |
  | Y% by firm size | Small 22.9% · Medium 26.3% · Large 20.3% |

- **If asked "Isn't the Green Score made up?":** "The weights are ours, so we publish them. When we change any of them by 20%, at most 1.9% of firms move to another quadrant, and equal weights give 21% instead of 23%."

### D3. Different survey rounds, small samples, no synthetic data
- **Say:** "The five countries were surveyed in different years, and one sample is small. We say so on the chart."
- **Evidence:**
  - Kenya and Uganda are 2025 rounds; Ghana, Rwanda and Tanzania are 2023. The question layouts differ (2023: combined `k82` / `k162`; 2025: split `k82a/b`, `k162a/b`; electricity cost `n2b` yearly vs `c32b` monthly). Both layouts are mapped in `etl_es.py` and documented in `docs/es_codebook.md`.
  - Rwanda has only 358 firms, so its 13.6% has the widest uncertainty.
  - The Philippines (2023) is in the download but **outside the matrix**: the story is East and West Africa, and the medians are pooled across African countries.
- **Synthetic demo dropped:** the planned synthetic firm sample (Step 16) was cancelled once real microdata arrived. **No synthetic data is used anywhere** in the app, the API, the slides or the video.

### D4. Country Lens: Rwanda's data is older
- **Say:** "Rwanda has no Findex survey after 2017, so we place it in the nearest market type, but we don't use it to build the types and we never pick it as 'where next'."
- **What we did:**
  - Clusters are fitted on the 35 Sub-Saharan countries that have 2024 data.
  - Rwanda (2017) is placed afterwards with the same scaling: `cluster_fit_on = "assigned_from_older_data"`, with a note on its detail card.
  - Only green-matrix countries with a survey from 2017 on get this fallback, so Angola, Burundi, Sudan, Somalia (2014), the Central African Republic (2017) and South Sudan (2021) stay off the map.

---

## E. Product & privacy

### E1. Segments, not individuals
- **Say:** "Loan officers pick customer *segments* for outreach campaigns. They don't call individual survey respondents."
- **What we did:**
  - The deployed app shows cohorts (country × location × phone × job), each with at least 20 people.
  - The per-person list stays local and appears only in the demo video.
  - No raw or row-level data is in the public repo. `tests/test_data_policy.py` enforces this.
- **If asked "Can Amina see individual customers?":** "In production, yes: she'd score *her own* customers through the API, as in the 'Score a Profile' screen. The survey data is only for training."

### E2. Template explanations (optional AI rewrite)
- **Say:** "Explanations come from the model's SHAP values turned into sentences by a template. An optional AI rewrite only rephrases them."
- **AI rewrite** (Step 17, `LLM_ENABLED`; off by default in the code, **on in the demo** since 30/11, `/health → llm.enabled: true, prebuilt: 15`):
  - it only rewrites the template, which stays the source of truth;
  - a guardrail rejects any rewrite that changes the score ("82/100"), drops the suggested product, runs over 700 characters, or uses banned words ("probability", "chance", "%", "because", "creditworthy", "repay", any gender word);
  - if there is no answer within 3 s, or anything fails, the template is shown;
  - the response says `source: "llm"` or `source: "template"`, and the score card shows "AI-written" or "Template" under the text;
  - **privacy:** when it is on, only the template paragraph (no gender, no IDs, no raw profile) is sent to Anthropic's API.

  For the demo, rewrites for the presets and top groups are generated ahead of time and reviewed by a person (`artifacts/llm/rewrites.json`), so the sample customers and top groups never show an unreviewed text.
- **Limit: the guardrail can't catch everything.** It checks the score, the product and banned words, not meaning. In the review of the first 15 rewrites, 3 failed our rules even though they passed the guardrail: two added outreach advice, and one called 51 vs a bar of 60 "just below". They were regenerated, and one was trimmed by hand. A **live** rewrite (any profile that isn't pre-built) gets no human review, so the score card labels it "AI-written" and the template stays the source of truth.
- **How:** the top 3 features pushing the score up and the top 3 pushing it down (SHAP, summed per original feature; with the base value they add up exactly to the model's raw log-odds output). They are phrased as "signals that raise / lower the score", never "because".
- **Left out on purpose:** country (market context; the bar is already per country), and urban/rural for Tanzania (inverted flag, A2).
- **Limit:** the wording is simple. Without the LLM it can sound repetitive, but it never invents a reason that isn't in the SHAP output.
- **If asked "Can the AI make things up?":** "It can only rephrase. A code check rejects any rewrite that changes the score or product or uses probability language, and then we show the template."
- **Limit:** SHAP shows what the *model* relies on, not what causes account ownership (B3). "Has no mobile phone" as a barrier doesn't mean a phone alone opens an account.

### E3. Free hosting
- **Say:** "The demo runs on free tiers. That's a cost choice, not an architecture limit."
- **Limits:**
  - Render's free API sleeps when idle: the first call can take about 30 s. A GitHub Action pings `/health` every 10 minutes, and the app switches to **local mode** (same code and model, in-process) instead of waiting. The footer shows which one served the answer.
  - The decision log (`decisions.sqlite`) is not permanent on Render: **a redeploy wipes it**, so we don't redeploy after recording the video. Local mode keeps decisions in the session, with a CSV download.
  - **Sign-in is a name, not an account.** There is no password. The name is kept in the URL (`?officer=Amina`) so a refresh keeps you signed in, and your decision history is loaded back from `GET /decisions?officer=`.
  - **The decision history is public in the demo.** Anyone who types the same name, or calls `GET /decisions?officer=` with it, sees that officer's subject ids and decisions. It never contains profiles, scores or customer names.
  - The demo was deployed from Ramsey's fork while the repo was private. The repo is now public under the `240-greenlend` organization, with Ramsey as admin, so Render and Streamlit Cloud can deploy from it directly.
- **If asked "Can anyone see Amina's decisions?":** "In this demo, yes: sign-in is just a name, so the judges can try it without an account. The log only holds subject ids and decisions, never profiles. Production would put the bank's login (SSO) in front, with one store per bank."
- **Scale path:** add auth (bank SSO), a Postgres decision store and scheduled retraining when new Findex or Enterprise Surveys rounds arrive.

### E4. No customer names, by design
- **Say:** "GreenLend never stores a customer's name. A decision is saved against a reference, and the bank's own system knows who that is."
- **What is stored:** for a sample customer, its id (`preset-wanjiru`); for a custom profile, `custom-<reference>`, where the reference is typed by the officer or generated (e.g. `KE-482913`). Names typed in that field are rejected (a reference needs at least one digit). The profile and the score are not stored with the decision; the explanation text is stored only if Amina edits it.
- **Why:** data minimisation. The app is shared by anyone with the link, the decision log is public in the demo (E3), and the model never needs a name. If the log leaked, it would hold references, not people.
- **Effect for Amina:** the history shows "custom-KE-482913, accept", not "Jane, accept". To know who that was, she needs her own records. The reference is shown on the result, and after a decision on a custom profile the app says *"Saved as KE-482913. GreenLend stores references, not names."*
- **Limit:** a reference blocks names, not every identifier: an officer could still type a national ID or phone number (C3). The edited explanation is free text, so a name could be typed there too; production would screen it or drop it from the log.
- **Production:** the reference would be the bank's customer ID from its CRM, so the officer sees the name in the bank's system, and GreenLend still stores none.
- **If asked "Why can't I see the customer's name?":** "On purpose. The app doesn't need it to score or explain, and not storing it means a leak exposes no one. In a bank, the reference links back to the customer record."

---

## Words to avoid on stage

| Don't say | Say instead |
|---|---|
| "probability of getting a loan", "70% chance" | "inclusion score of 70 out of 100, for ranking" |
| "creditworthy", "eligible for credit" | "likely to adopt formal finance" |
| "the model is fair" | "we audit outcomes by gender and location; here's the gap" |
| "green-certified firms" | "firms/countries with stronger green practices (proxy score)" |
| "green firms in Kenya are…" (from the local per-firm view) | "17% of Kenya's firms are a priority for green lending (1,024 firms surveyed, 2025)" |
| "phones matter less now" | "the drivers shifted between the two surveys" |
| "accuracy of 86%+" | "PR-AUC of X vs a 14% base rate" |
