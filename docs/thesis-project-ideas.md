---
tags: [thesis, project-ideas, data-analysis, machine-learning, deep-learning, moc-registry]
date: 2026-07-12
project: moc-registry
status: draft
---

# Thesis / Capstone Project Ideas — MOC Business Registry Data

Candidate project ideas for a Master of Data Science and Engineering thesis or
capstone, based on the data scraped from the Cambodia Ministry of Commerce
business registration API (see [[api]]) into the local registry
(see [[database-schema]]). Grouped into two tracks: (1) data analysis /
statistical, and (2) machine learning / deep learning.

## What the data actually supports

From `companies`, `company_directors`, `company_business_activities`,
`company_history`, and `fetch_runs`:

- **Firm attributes**: legal type, sub-type, status, origin, registration
  date, submission date, re-registration flag
- **Geography**: province/district/commune/village, lat/lon (sparse)
- **Workforce**: total/female employees, total/female foreign employees
- **People**: directors with name, nationality (via address country_code),
  role type, board-membership flag, contact info, SCD2 tenure
  (`valid_from`/`valid_to`/`is_current`)
- **Industry**: business objective + business activity codes (a taxonomy),
  SCD2 over time
- **Change events**: field-level diffs per fetch run in `company_history`
- **Text**: bilingual company names (`name_en`, `name_kh`) — useful for NLP

Anything not in this list (revenue, capital, employee counts pre-2015, etc.)
isn't available from this source — scope ideas accordingly.

---

## Track A — Data Analysis (20 ideas)

1. **Business formation trends over time** — monthly/yearly new-registration
   counts, decomposed by legal type and province; identify growth eras vs.
   the 2020–2021 COVID dip.
2. **Geographic concentration of firms** — choropleth of company density by
   province/district; compute a Herfindahl or Gini index of spatial
   concentration (expect heavy Phnom Penh dominance).
3. **Industry composition by province** — cross-tab `business_objective_code`
   × province to find each province's economic specialization (e.g.,
   agriculture provinces vs. Phnom Penh services).
4. **Gender representation in company leadership** — share of female
   directors and female board directors over time and by industry.
5. **Workforce gender gap by sector** — `employee_female / employee_total`
   ratios per `business_objective_code`, tested for statistically
   significant differences across sectors.
6. **Foreign ownership/participation footprint** — director nationality mix
   (via `country_code`) by province and industry; map foreign-director
   hotspots.
7. **Foreign workforce intensity** — `employee_total_foreigner` ratios by
   industry and firm size, flagging sectors reliant on foreign labor.
8. **Legal-form choice patterns** — distribution of `company_type` /
   `company_sub_type` over time; test whether Private Limited Company
   dominance is increasing.
9. **Firm survival/status analysis** — descriptive breakdown of `status`
   categories (APPROVED, etc. — extend as more statuses are observed) and
   how status composition shifts by registration cohort.
10. **Re-registration patterns** — analyze `is_reregister` flag: which
    provinces/industries have higher re-registration rates and why that
    might correlate with the 2016–2019 re-registration policy push.
11. **Seasonality of registrations** — day-of-week / month-of-year
    registration patterns; test for policy-driven spikes (e.g., fee
    holidays, deadlines).
12. **Registration-to-submission lag analysis** — distribution of
    `reg_date - submitted_date`, by province and origin channel
    (`origin` field, e.g., FM_PENHCHET), to assess processing efficiency.
13. **Company name linguistic analysis** — compare `name_en` vs `name_kh`
    conventions (transliteration patterns, use of English loanwords in
    Khmer business naming) as a socio-linguistic study.
14. **Director network descriptive stats** — degree distribution of
    directors who sit on multiple companies (multi-directorship), using
    `(first_name_en, last_name_en, type_code)` as the entity key.
15. **Director tenure analysis** — using SCD2 `valid_from`/`valid_to`, compute
    average director tenure per company and turnover rate by industry.
16. **Business activity taxonomy coverage** — frequency analysis of
    `business_activity_code` to find the most/least common declared
    activities and any long-tail sparsity issues worth flagging for policy.
17. **Urban vs. rural firm profile comparison** — compare firm type,
    employee counts, and industry mix between capital/municipality
    districts vs. rural districts.
18. **Data quality / completeness audit** — quantify missingness across
    fields (lat/lon, postcode, contact info) by province and by
    `detail_fetched` status; useful as a methodology chapter on
    web-scraped administrative data.
19. **Change-log churn analysis** — using `company_history`, identify which
    fields change most often post-registration (name corrections, status
    updates, address changes) and what that implies about data governance.
20. **Comparative province economic profile dashboard** — a Tableau/Power
    BI/Streamlit dashboard combining registration volume, industry mix,
    gender stats, and foreign participation per province for policymakers.

## Track B — Machine Learning / Deep Learning (20 ideas)

1. **Company status/approval prediction** — classification model (logistic
   regression, gradient boosting) predicting `status` outcome from firm
   attributes at submission time.
2. **Business survival / re-registration risk model** — predict likelihood
   of `is_reregister` or later status change using firm + director +
   activity features; frame as churn/survival analysis (Cox proportional
   hazards or gradient-boosted survival models).
3. **Industry classification from company name (NLP)** — train a text
   classifier (TF-IDF + SVM, or a fine-tuned small transformer) to predict
   `business_objective_code` from `name_en`/`name_kh` alone — useful for
   cases where activity codes are missing.
4. **Bilingual company-name matching model** — deep learning model (Siamese
   network / cross-lingual embeddings) to verify `name_en`↔`name_kh` are
   correct transliterations of each other, flagging data-entry errors.
5. **Named entity recognition on addresses** — sequence-labeling model
   (BiLSTM-CRF or fine-tuned transformer) to parse free-text
   `house_number`/`street_number` fields into structured components, since
   these are messy/unstructured strings.
6. **Employee count imputation model** — regression model predicting
   missing/zero `employee_total` from firm type, industry, province, and
   age of company, to fill known data gaps.
7. **Geocoding model for missing lat/lon** — since many records have
   `latitude/longitude = 0`, train a model (or use administrative-code
   lookup + ML fallback) to impute coordinates from
   province/district/commune/village codes.
8. **Director-company bipartite graph embeddings** — use node2vec/GNN
   (e.g., GraphSAGE) on the director↔company bipartite graph to learn
   embeddings, then cluster to find business-group / conglomerate
   structures not officially declared.
9. **Shell-company / anomaly detection** — unsupervised anomaly detection
   (isolation forest, autoencoder) flagging companies with suspicious
   patterns (e.g., zero employees + foreign directors + generic name +
   rapid re-registration) as a fraud/compliance-risk screening tool.
10. **Director identity resolution / deduplication** — since directors
    lack a stable ID, build an entity-resolution model (feature-based
    matching + clustering, or a learned similarity network) to merge
    likely-duplicate director records across companies more robustly than
    exact name matching.
11. **Time-series forecasting of registration volume** — forecast future
    monthly registrations per province/industry using
    ARIMA/Prophet/temporal-CNN or an LSTM, for MOC capacity planning.
12. **Foreign investment sector clustering** — unsupervised clustering
    (k-means/HDBSCAN) of industries by foreign-director and
    foreign-employee intensity to identify FDI-attractive clusters.
13. **Company-type recommendation model** — given a declared business
    objective/activity and province, predict the most common/appropriate
    `company_type` chosen by similar firms (a "smart form" assistant for
    registrants).
14. **Business activity graph / co-occurrence embeddings** — learn
    embeddings of `business_activity_code`s from companies that declare
    multiple activities (if present) to build an industry-similarity map,
    useful for market/competitor analysis tools.
15. **Deep learning name-based gender/nationality inference** — a
    character-level RNN/transformer predicting director nationality or
    likely origin from `first_name_kh`/`last_name_kh`, validated against
    known `country_code`, to study labor-market composition where
    nationality fields are sparse.
16. **Spatial hotspot / clustering model for new business formation** —
    DBSCAN or spatial GNN on lat/lon + reg_date to detect emerging
    commercial hotspots (e.g., new development zones) as they form.
17. **Province-level economic activity index via embeddings** — combine
    firm counts, industry mix, and workforce stats into a learned
    low-dimensional province embedding (autoencoder or PCA baseline) for
    downstream socio-economic clustering/benchmarking.
18. **Registration-processing-time prediction** — regression/gradient
    boosting model predicting `reg_date - submitted_date` lag from
    province, origin channel, and company type, to identify bottlenecks.
19. **OCR + document pipeline extension (optional, needs new data)** — if
    scanned incorporation certificates become available, a CNN/transformer
    OCR pipeline to extract structured fields, feeding back into the
    `companies` table (stretch goal beyond current schema).
20. **LLM-based structured data extraction & QA agent** — fine-tune or
    prompt-engineer an LLM (with retrieval over `company_business_activities`
    and `company_directors`) to answer natural-language questions about the
    registry (e.g., "how many foreign-directed manufacturing firms
    registered in Kandal since 2023?") — a practical RAG/agent capstone.

---

## Notes on scoping a thesis

- Track A projects are lower-risk, faster to execute, and better suited to a
  6-month capstone; several (2, 5, 6, 14) combine well into one geographic +
  network chapter.
- Track B items 8–10 and 20 are the most novel/publishable (graph-based
  entity resolution and anomaly detection on an under-studied
  administrative dataset), but need the director/activity SCD2 tables to be
  reasonably populated first — check `detail_fetched` coverage
  (see [[database-schema]]) before committing.
- Items 3–5 and 15 are good if the thesis should showcase NLP/DL skills
  specifically, since most of the registry is structured/tabular otherwise.

---

## Pros, cons, and examples

### Track A — Data Analysis

1. **Business formation trends over time**
   - Pro: easy to execute, clean time-series data, strong narrative (COVID dip).
   - Con: fairly generic/expected — low novelty for a thesis contribution.
   - Example: new registrations dropped 35% in Q2 2020, recovered by 2022, with
     Private Limited Companies driving the rebound.
2. **Geographic concentration of firms**
   - Pro: visually compelling (maps), well-established methodology (Gini/HHI).
   - Con: result is predictable (Phnom Penh dominates) — needs a twist to be
     interesting.
   - Example: HHI of 0.42 across provinces shows extreme concentration vs.
     Vietnam's 0.18.
3. **Industry composition by province**
   - Pro: directly useful for policymakers; pairs naturally with #2.
   - Con: business objective codes may be noisy/inconsistent, requiring cleanup.
   - Example: Kandal shows 60% agriculture-code firms vs. Phnom Penh's 70%
     services.
4. **Gender representation in company leadership**
   - Pro: social relevance, fundable/citable topic (gender + development).
   - Con: missing/inferred gender fields could bias results if not validated.
   - Example: female board-director share rose from 18% (2015) to 27% (2024).
5. **Workforce gender gap by sector**
   - Pro: statistically rigorous (hypothesis testing), complements #4.
   - Con: `employee_female`/`employee_total` fields may be sparse for older
     firms.
   - Example: garment sector shows 65% female workforce vs. construction's 8%.
6. **Foreign ownership/participation footprint**
   - Pro: timely (FDI policy relevance), good for maps.
   - Con: nationality inferred via `country_code` on address — indirect proxy,
     may mislabel.
   - Example: Chinese-national directors cluster heavily in Sihanoukville real
     estate.
7. **Foreign workforce intensity**
   - Pro: complements #6, policy-relevant (labor law compliance).
   - Con: same sparsity risk as #5 for foreign employee counts.
   - Example: manufacturing firms average 12% foreign workforce vs. 2%
     economy-wide.
8. **Legal-form choice patterns**
   - Pro: simple, clean categorical data, good baseline chapter.
   - Con: low analytical depth on its own — best as a supporting section, not
     a full thesis.
   - Example: Private Limited Company share rose from 55% to 78% of new
     registrations (2015–2024).
9. **Firm survival/status analysis**
   - Pro: foundational for later ML work (Track B #1–2).
   - Con: status categories may be limited/coarse (e.g., mostly "APPROVED"),
     limiting variance.
   - Example: 92% of registrations reach APPROVED status within 30 days; the
     remainder stall in review.
10. **Re-registration patterns**
    - Pro: ties to a real policy event (2016–2019 push) — strong causal
      narrative.
    - Con: needs external policy documentation to interpret correctly;
      correlation ≠ causation risk.
    - Example: re-registration spiked 3x in provinces bordering the 2017
      compliance deadline.
11. **Seasonality of registrations**
    - Pro: fun, easy technique (STL decomposition), quick win.
    - Con: thin as a standalone thesis chapter — needs pairing with something
      else.
    - Example: registrations spike every December ahead of fiscal-year-end fee
      changes.
12. **Registration-to-submission lag analysis**
    - Pro: actionable for government efficiency reform — good "impact"
      framing.
    - Con: `origin` channel field may be too coarse to explain variance well.
    - Example: online-channel submissions process 5 days faster than
      in-person on average.
13. **Company name linguistic analysis**
    - Pro: distinctive, interdisciplinary (socio-linguistics + data science) —
      high novelty.
    - Con: requires Khmer linguistic expertise to interpret findings
      credibly.
    - Example: 40% of Khmer names embed untransliterated English loanwords
      like "សេវាកម្ម Tech".
14. **Director network descriptive stats**
    - Pro: sets up graph-based Track B work (#8, #10); interesting
      business-group insight.
    - Con: name-based entity matching without stable IDs is noisy — false
      merges likely.
    - Example: one director-name cluster sits on 14 companies across 3
      industries — possible conglomerate.
15. **Director tenure analysis**
    - Pro: SCD2 fields make this technically clean; good methods showcase.
    - Con: tenure may be truncated by data collection start date, biasing
      averages downward.
    - Example: median director tenure is 3.2 years, with high turnover in
      construction firms.
16. **Business activity taxonomy coverage**
    - Pro: useful methodology/data-quality contribution.
    - Con: purely descriptive — weak as a sole thesis focus.
    - Example: top 10 activity codes cover 80% of firms; the remaining 200+
      codes are long-tail (<0.1% each).
17. **Urban vs. rural firm profile comparison**
    - Pro: clear comparative framing, good for a development-economics angle.
    - Con: rural sample sizes may be too small for robust statistical tests.
    - Example: rural firms average 4 employees vs. 22 for urban firms in the
      same industry.
18. **Data quality/completeness audit**
    - Pro: low-risk, always defensible as a methods chapter; strengthens all
      other work.
    - Con: not exciting alone — reviewers may see it as "just cleaning," not a
      contribution.
    - Example: 45% of records have lat/lon = 0, concentrated in provinces
      fetched before 2020.
19. **Change-log churn analysis**
    - Pro: novel use of an underused table (`company_history`); good
      governance angle.
    - Con: requires understanding *why* fields change (clerical fix vs. real
      event) — hard without external context.
    - Example: address changes account for 60% of all post-registration
      edits.
20. **Comparative province economic profile dashboard**
    - Pro: tangible deliverable, demonstrates applied/engineering skill, easy
      to demo to a committee.
    - Con: more "product" than "research" — pair with a written analytical
      chapter to satisfy thesis rigor.
    - Example: an interactive Streamlit map letting a ministry official
      filter by province and see gender/industry stats live.

### Track B — Machine Learning / Deep Learning

1. **Company status/approval prediction**
   - Pro: classic, well-understood ML pipeline — safe, gradeable.
   - Con: if status is overwhelmingly one class (e.g., 92% APPROVED), model is
     trivial/imbalanced.
   - Example: gradient boosting predicts approval with 90% accuracy but only
     55% recall on the rare "rejected" class.
2. **Business survival/re-registration risk model**
   - Pro: real business value; survival analysis is a respected, rigorous
     methodology.
   - Con: "survival" is hard to define precisely without a clear
     failure/closure signal in the data.
   - Example: Cox model shows foreign-directed firms have 1.8x
     re-registration hazard vs. domestic firms.
3. **Industry classification from company name (NLP)**
   - Pro: clear, measurable task (accuracy/F1); directly useful for filling
     missing activity codes.
   - Con: company names are often generic ("XYZ Co., Ltd") and weakly
     predictive of industry.
   - Example: a fine-tuned transformer predicts business_objective_code from
     name alone at 68% top-1 accuracy.
4. **Bilingual company-name matching model**
   - Pro: directly useful data-quality tool; novel cross-lingual
     (Khmer–English) application.
   - Con: needs labeled ground truth of "correct" transliterations, which may
     not exist and requires manual annotation.
   - Example: Siamese network flags "សុខា Trading" ↔ "Sokha Trading Co." as
     correct but "សុខា" ↔ "Vichea Group" as mismatched.
5. **Named entity recognition on addresses**
   - Pro: solves a real messy-data problem; sequence labeling is a solid ML
     technique to showcase.
   - Con: needs manually labeled training data — address formats may be too
     inconsistent for good generalization.
   - Example: BiLSTM-CRF extracts "House #12, St. 271" into structured
     house_number/street_number fields.
6. **Employee count imputation model**
   - Pro: practical, fills real gaps for other analyses (Track A #5, #7).
   - Con: imputed values could introduce circular bias if reused in
     downstream analysis without caveats.
   - Example: regression imputes employee_total for zero-value records using
     firm age, type, and province.
7. **Geocoding model for missing lat/lon**
   - Pro: solves the biggest data-quality gap (Track A #18 shows 45%
     missing); high practical value.
   - Con: administrative-code lookup alone may solve most of it without
     needing ML — could be "not ML enough."
   - Example: model imputes commune-level centroid coordinates for the 45% of
     records with lat/lon = 0.
8. **Director-company bipartite graph embeddings**
   - Pro: highly novel — most publishable idea; reveals undisclosed business
     groups.
   - Con: depends on unreliable director-entity resolution (#10) — garbage
     in, garbage out.
   - Example: GraphSAGE embeddings cluster 5 shell-like firms sharing 3
     directors into one detected "group."
9. **Shell-company/anomaly detection**
   - Pro: high real-world relevance (compliance/AML), strong "so what" for a
     thesis defense.
   - Con: no labeled ground truth for "shell company" — validation is
     inherently weak/subjective.
   - Example: isolation forest flags 120 firms with zero employees + generic
     names + rapid re-registration as high-risk.
10. **Director identity resolution/deduplication**
    - Pro: foundational for #8, and Track A #14, #15 — high leverage if done
      well.
    - Con: hard problem without a ground-truth ID; evaluation metrics are
      tricky to construct.
    - Example: learned similarity model merges "SOK Dara" and "Dara Sok"
      (same person, name-order swap) across 3 companies.
11. **Time-series forecasting of registration volume**
    - Pro: clean technical exercise, useful for MOC capacity planning
      narrative.
    - Con: somewhat commoditized technique (Prophet/ARIMA) — limited novelty
      unless combined with covariates.
    - Example: LSTM forecasts Q1 2027 registrations within 8% MAPE,
      informing staffing needs.
12. **Foreign investment sector clustering**
    - Pro: policy-relevant (FDI targeting), unsupervised so no labels needed.
    - Con: cluster interpretation is subjective — risk of over-reading noise
      as insight.
    - Example: HDBSCAN reveals a distinct high-FDI cluster in textiles and
      real estate.
13. **Company-type recommendation model**
    - Pro: nice applied/product angle ("smart form assistant"), demoable.
    - Con: low research depth — closer to a heuristic lookup than deep ML.
    - Example: given "retail, Phnom Penh," model recommends Private Limited
      Company (87% of similar firms chose it).
14. **Business activity graph/co-occurrence embeddings**
    - Pro: useful industry-similarity tool, reusable for #12/#16.
    - Con: only works if companies commonly declare multiple activities — may
      not hold in this dataset.
    - Example: embeddings reveal construction and real-estate activity codes
      cluster tightly, informing market maps.
15. **Deep learning name-based gender/nationality inference**
    - Pro: interesting NLP application to a genuine data gap (sparse
      nationality fields).
    - Con: ethically sensitive — inferring nationality/ethnicity from names
      risks bias and misuse; needs careful framing.
    - Example: character-level RNN predicts director nationality from Khmer
      name script with 75% validation accuracy.
16. **Spatial hotspot/clustering model for new business formation**
    - Pro: visually compelling, good use of lat/lon + time together.
    - Con: constrained by the same sparse-coordinates problem noted in Track
      A #18 — needs #7 solved first.
    - Example: DBSCAN detects a new commercial hotspot emerging in Sen Sok
      district post-2022.
17. **Province-level economic activity index via embeddings**
    - Pro: elegant way to summarize many variables into one benchmarking
      tool.
    - Con: hard to validate an unsupervised index against ground truth — risk
      of "black box" criticism.
    - Example: autoencoder-derived index ranks Kandal above Kampong Cham
      despite similar firm counts, due to industry mix.
18. **Registration-processing-time prediction**
    - Pro: actionable for government efficiency; regression is
      straightforward to evaluate.
    - Con: overlaps heavily with Track A #12 — could be redundant unless
      framed as a genuinely predictive (not just descriptive) task.
    - Example: gradient boosting predicts processing lag within ±3 days using
      province and origin channel.
19. **OCR + document pipeline extension**
    - Pro: technically impressive, extends the project beyond current scope.
    - Con: needs entirely new data (scanned certificates) that doesn't
      currently exist — high risk of stalling the thesis.
    - Example: CNN-based OCR extracts registration number and company name
      from a scanned certificate image.
20. **LLM-based structured data extraction & QA agent**
    - Pro: trendy, practical, demoable end product; strong "applied AI"
      narrative for a capstone.
    - Con: risk of being seen as "just prompting an API" rather than original
      research unless evaluation is rigorous.
    - Example: a RAG agent answers "How many foreign-directed manufacturing
      firms registered in Kandal since 2023?" by querying the registry and
      citing source rows.

### Overall recommendation

Track A #2 + #5 + #6 + #14 (geography + gender + foreign labor + director
networks) combine into one strong, low-risk 6-month thesis. If you want higher
novelty/publishability, Track B #8–10 (director graph + entity resolution +
anomaly detection) is the most distinctive path, but only viable if
`detail_fetched` coverage on directors is solid — worth checking that first.
