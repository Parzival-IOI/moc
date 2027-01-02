-- Cambodia Ministry of Commerce business registration registry.
-- PostgreSQL schema. See docs/api.md for the source API shapes this mirrors.

-- One row per pipeline execution (a daily or quarterly sync).
CREATE TABLE IF NOT EXISTS fetch_runs (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at          TEXT NOT NULL,
    finished_at         TEXT,
    status              TEXT NOT NULL DEFAULT 'running', -- running | success | failed | blocked
    params_json         TEXT,
    pages_fetched       INTEGER NOT NULL DEFAULT 0,
    companies_seen      INTEGER NOT NULL DEFAULT 0,
    companies_created   INTEGER NOT NULL DEFAULT 0,
    companies_updated   INTEGER NOT NULL DEFAULT 0,
    companies_unchanged INTEGER NOT NULL DEFAULT 0,
    errors_count        INTEGER NOT NULL DEFAULT 0,
    error_detail        TEXT,
    prefect_flow_run_id TEXT
);

-- Current known state of each company, one row per single_id (the stable
-- registration number, e.g. "1000284173" -- used as PK instead of Mongo's
-- _id, which is kept as source_id for traceability back to the source).
CREATE TABLE IF NOT EXISTS companies (
    single_id                  TEXT PRIMARY KEY,
    source_id                  TEXT UNIQUE,
    name_en                    TEXT,
    name_kh                    TEXT,
    company_type               TEXT,
    type_code                  TEXT,
    type_desc_en                TEXT,
    type_desc_kh                TEXT,
    type_parent_code             TEXT,
    company_sub_type              TEXT,
    status                        TEXT,
    origin                        TEXT,
    is_reregister                 INTEGER,
    reg_date                      TEXT,
    submitted_date                TEXT,

    country_code                  TEXT,
    province_code                 TEXT,
    province_name_en              TEXT,
    province_name_kh              TEXT,
    district_code                 TEXT,
    district_name_en              TEXT,
    district_name_kh              TEXT,
    commune_code                  TEXT,
    commune_name_en               TEXT,
    commune_name_kh               TEXT,
    village_code                  TEXT,
    village_name_en               TEXT,
    village_name_kh                TEXT,
    house_number                   TEXT,
    street_number                   TEXT,
    postcode                         TEXT,
    foreign_address                   TEXT,
    latitude                           DOUBLE PRECISION,
    longitude                           DOUBLE PRECISION,

    contact_email                       TEXT,
    contact_phone                        TEXT,
    contact_mobile_phone                  TEXT,

    employee_total                        INTEGER,
    employee_female                        INTEGER,
    employee_total_foreigner                INTEGER,
    employee_female_foreigner                 INTEGER,

    detail_fetched              INTEGER NOT NULL DEFAULT 0,
    raw_search_json             TEXT,
    raw_detail_json             TEXT,

    first_seen_at               TEXT NOT NULL,
    last_seen_at                TEXT NOT NULL,
    last_detail_synced_at       TEXT,
    last_changed_at             TEXT,
    created_at                  TEXT NOT NULL,
    updated_at                  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_companies_name_en ON companies(name_en);
CREATE INDEX IF NOT EXISTS idx_companies_name_kh ON companies(name_kh);
CREATE INDEX IF NOT EXISTS idx_companies_status ON companies(status);
CREATE INDEX IF NOT EXISTS idx_companies_province_code ON companies(province_code);
CREATE INDEX IF NOT EXISTS idx_companies_reg_date ON companies(reg_date);
CREATE INDEX IF NOT EXISTS idx_companies_detail_fetched ON companies(detail_fetched, last_detail_synced_at);

-- Columns added after the first release.
ALTER TABLE companies ADD COLUMN IF NOT EXISTS missing_since TEXT;
ALTER TABLE fetch_runs ADD COLUMN IF NOT EXISTS register_totals TEXT;

-- Append-only field-level change log. Written whenever an upsert detects a
-- tracked field differs from the value already stored for that single_id.
CREATE TABLE IF NOT EXISTS company_history (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    single_id     TEXT NOT NULL REFERENCES companies(single_id),
    fetch_run_id  BIGINT REFERENCES fetch_runs(id),
    field_name    TEXT NOT NULL,
    old_value     TEXT,
    new_value     TEXT,
    changed_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_company_history_single_id ON company_history(single_id, changed_at);

-- SCD2-style history of directors per company. The API gives no stable
-- director ID, so "the same director" is matched within a company by
-- (first_name_en, last_name_en, type_code). valid_to IS NULL / is_current=1
-- marks the currently active roster.
CREATE TABLE IF NOT EXISTS company_directors (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    single_id           TEXT NOT NULL REFERENCES companies(single_id),
    first_name_en        TEXT,
    first_name_kh         TEXT,
    last_name_en           TEXT,
    last_name_kh             TEXT,
    type_code                 TEXT,
    is_board_director          INTEGER,
    email                       TEXT,
    telephone                    TEXT,
    mobile_phone                  TEXT,
    country_code                   TEXT,
    province_code                   TEXT,
    district_code                    TEXT,
    commune_code                      TEXT,
    village_code                       TEXT,
    house_number                        TEXT,
    street_number                        TEXT,
    valid_from                           TEXT NOT NULL,
    valid_to                             TEXT,
    is_current                           INTEGER NOT NULL DEFAULT 1,
    fetch_run_id                         BIGINT REFERENCES fetch_runs(id)
);

CREATE INDEX IF NOT EXISTS idx_company_directors_single_id ON company_directors(single_id, is_current);

-- SCD2-style history of a company's declared business activities.
CREATE TABLE IF NOT EXISTS company_business_activities (
    id                          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    single_id                   TEXT NOT NULL REFERENCES companies(single_id),
    business_objective_code     TEXT,
    business_objective_desc_kh  TEXT,
    business_activity_code      TEXT,
    business_activity_desc_kh   TEXT,
    valid_from                  TEXT NOT NULL,
    valid_to                    TEXT,
    is_current                  INTEGER NOT NULL DEFAULT 1,
    fetch_run_id                BIGINT REFERENCES fetch_runs(id)
);

CREATE INDEX IF NOT EXISTS idx_company_business_activities_single_id
    ON company_business_activities(single_id, is_current);
