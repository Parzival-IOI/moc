---
tags: [project, moc-registry, overview]
date: 2026-07-10
project: moc-registry
status: active
---

# MOC Business Registration Fetcher

A Prefect pipeline that pulls Cambodia's Ministry of Commerce business
registration registry (see [[api]] for the source API) into a local SQLite
database, re-syncing quarterly and merging each run with what's already on
file rather than replacing it.

## Why

The Ministry of Commerce exposes a public search + detail API with no bulk
export. To have a queryable local copy of the registry that improves over
time (tracking status changes, director turnover, etc.) rather than a
disposable one-off dump, the fetch needed to be idempotent, repeatable on a
schedule, and resilient to partial/sparse API responses.

## Components

- **Code**: `src/moc_registry/` (not yet a git repo, as of 2026-07-10)
- **Database**: SQLite at `data/moc.db`, schema in `src/moc_registry/schema.sql`
- **Orchestration**: Prefect flows in `src/moc_registry/flows.py`, deployed
  quarterly via `src/moc_registry/deploy.py`

## Related notes

- [[database-schema]] — table design and why `single_id` (not the source's
  Mongo `_id`) is the primary key
- [[fetch-strategy-and-rate-limiting]] — how the full roster gets
  discovered, Prefect flow structure, and how the client stays polite to a
  public government API
- [[data-merge-strategy]] — why a quarterly re-scrape merges into existing
  data instead of overwriting it, and how that's enforced
- [[api]] — the source API's endpoints and sample payloads (pre-existing note)

> Database is now PostgreSQL, see [[postgres-migration]].

- [[daily-sync-and-api-checks]] (2027-01-02): daily sync, API change check,
  disappeared companies
