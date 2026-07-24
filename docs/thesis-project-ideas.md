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
