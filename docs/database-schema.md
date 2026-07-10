---
tags: [database, schema, sqlite, moc-registry]
date: 2026-07-10
project: moc-registry
status: implemented
---

# Database Schema

Part of [[moc-registry-fetcher]]. Full DDL lives in `src/moc_registry/schema.sql`.

## Tables

| Table | Purpose |
|---|---|
| `companies` | Current known state, one row per `single_id`. |
| `company_history` | Append-only log of tracked-field changes between runs. |
| `company_directors` | SCD2 history of each company's director roster. |
| `company_business_activities` | SCD2 history of each company's declared business activities. |
| `fetch_runs` | One row per pipeline execution, with counts and status. |

## Key decisions

**Primary key is `single_id`, not the source's Mongo `_id`.**
`single_id` (e.g. `1000284173`) is the stable registration number used
throughout the source UI/API; the Mongo `_id` is kept as `companies.source_id`
for traceability, and turned out to be what the *detail* endpoint actually
expects as `{company_id}` in the URL — confirmed against the live API, not
assumed from the docs alone.

**Geography is denormalized, not normalized into lookup tables.**
Province/district/commune/village names are stored inline (code + English/Khmer
name) directly on `companies` and `company_directors`, rather than as separate
`provinces`/`districts`/`communes`/`villages` tables. The source API already
sends geography fully denormalized on every record, and village codes aren't
even globally unique (`"Other"`, `"0"` recur across different communes) —
normalizing would have added join complexity without a real payoff for a
read-mostly registry.

**Directors and business activities use SCD2 (slowly-changing-dimension) history,
not a plain replace.**
The API assigns no stable ID to a director, so "the same director" is matched
within a company by `(first_name_en, last_name_en, type_code)`. On each detail
refresh, rows that disappeared from the roster are closed out
(`is_current = 0`, `valid_to` set) rather than deleted, new/changed ones are
inserted, and unchanged ones are left untouched. Same pattern for
`business_activities`, keyed by `(business_objective_code, business_activity_code)`.
See [[data-merge-strategy]] for why this shape was chosen.

**`company_history` is a generic field/old/new log, not one column per tracked field.**
Keeps the schema stable if the set of tracked fields changes later — the
tracked-field list (`TRACKED_COMPANY_FIELDS` in `repository.py`) lives in
code, not the schema.

**Raw payloads are kept.**
`companies.raw_search_json` / `raw_detail_json` store the latest raw API
response verbatim, as a hedge against fields that aren't modeled yet.

## Related notes

- [[moc-registry-fetcher]]
- [[fetch-strategy-and-rate-limiting]]
- [[data-merge-strategy]]
