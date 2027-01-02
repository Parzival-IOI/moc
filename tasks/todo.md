# SQLite -> shared PostgreSQL
- [x] Code: config, db, schema, repository, dashboard loaders
- [x] Deps, Docker compose, env, docs
- [x] Create `moc` database in ../postgres
- [x] Verify: sync writes, dashboard reads, container connects

## Review
Sync writes, repeat runs and rollback verified on a temporary database; container connects. Dashboard pages 6 and 8 need more data than the test sample.

# API contract check, daily sync, disappearance detection (plan, awaiting approval)

## Observed API behaviour (2027-01-02)
- `date_operator` GTE / EQ / LT / BETWEEN with `start_date` filters on registration date.
- An unreadable `start_date` is silently ignored and returns the whole register.
- Results are not sorted by date. Paging 540 rows at limit 50 and 100 gave no duplicates or gaps.
- `limit=200` and an empty `company_type` with no date filter timed out.
- Detail for an unknown id: HTTP 200, `status: -1`, "Company not found".

## 1. Contract check (`contract.py`)
- [x] Form: required keys and types for search and detail; any unknown key also counts as a change
- [x] Data: non-empty ids, parseable `reg_date`, register total not more than 2% below the last good run
- [x] Behaviour: date and register filters honoured, page 2 differs from page 1, unknown id says not found
- [x] Preflight before every run, and check every response before writing it
- [x] On failure: Telegram alert naming the difference, stop the run, mark `fetch_runs.status = 'blocked'`
- [x] Network errors and 5xx are reported as outages, not as API changes

## 2. Daily sync
- [x] `GTE` from (last successful run - 30 days), per register; the overlap catches backdated approvals
- [x] Fetch detail only for companies that have none yet
- [x] Telegram summary of new companies; cron `0 1 * * *`

## 3. Quarterly full sync
- [x] Full sweep, then refresh detail for every company seen
- [x] Incomplete sweep (rows collected != reported total) fails the run and marks nothing missing
- [x] Not seen in a complete sweep: confirm via detail endpoint, then set `companies.missing_since`
- [x] More than 1% missing: alert and mark nothing
- [x] Reappearing company clears `missing_since`; both changes go to `company_history`
- [x] Daily run skips while a quarterly run is active

## 4. Verify
- [x] Tests with a fake API for each contract failure and the missing/reappear cases
- [x] Run against a real PostgreSQL and a short live daily sync
- [x] Update README and `docs/` (new note, linked; no rewrites)

## Review
- 15 tests pass against a temporary PostgreSQL; live preflight, 664 search and 226 detail records validate.
- Live daily sync (3-day lookback): 18 new with detail, second run 0 new.
- Changed from plan: an incomplete sweep allows 0.1% (min 2) churn; date check allows one day for time zones.
- Not run: Docker build, the real `moc` database, a full quarterly sweep against the live API.
