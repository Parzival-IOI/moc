---
tags: [data-quality, merge, moc-registry]
date: 2026-07-10
project: moc-registry
status: implemented
---

# Data Merge Strategy (Quarterly Re-scrape)

Part of [[moc-registry-fetcher]]. Logic lives in `src/moc_registry/repository.py`.

## Why this matters

The fetcher runs every ~3 months against a live, public API. Each run has
to combine with everything scraped in prior runs, not treat the registry as
a fresh disposable dump — otherwise three months of accumulated history
(status changes, director turnover, prior contact info) could be silently
lost to something as mundane as one quarter's API response being sparser
than the last.

## How merging is enforced

**`companies` — upsert by `single_id`, with null-coalescing.**
Existing rows are updated in place. If a given fetch returns a null/empty
value for a field that already has a non-empty value on file, the existing
value is kept rather than overwritten — see `_coalesce_with_existing` in
`repository.py`. Only a genuine non-empty-to-different-value change counts
as an update and gets logged to `company_history`. This was added
specifically because the API can return sparse payloads (a field just
isn't present in a given response), and a blind overwrite would treat
"missing this time" the same as "actually cleared," which it isn't.

Verified with a synthetic test: seeded a company with full contact/employee
data, then re-upserted a sparse payload (empty contact fields) — confirmed
the original values survived — then re-upserted a payload with a genuine
status/email/employee-count change and confirmed it was applied *and*
logged to `company_history`, so the coalescing doesn't mask real updates.

**`company_directors` / `company_business_activities` — SCD2, not delete-and-replace.**
See [[database-schema]] for the matching-key details. A director or activity
missing from a given run's list has its row closed out (`is_current = 0`,
`valid_to` set), preserving the historical record instead of deleting it;
rows that didn't change aren't touched at all (no unnecessary history churn).

**Companies not re-discovered by a given run's search sweep aren't deleted.**
Because the search endpoint requires sweeping seed terms rather than a
single "list everything" call (see [[fetch-strategy-and-rate-limiting]]),
a company could in principle fall outside a given run's seed-term coverage.
Rather than treating "not found this run" as "no longer exists," the
company simply keeps its last known state and `last_seen_at` timestamp.

## Alternatives considered

- **Full replace per run** (drop and reload `companies`) — rejected: loses
  the point of the exercise, which is accumulating registry history over
  time, not just having the latest snapshot.
- **Always overwrite with whatever the API returns, no coalescing** — the
  original implementation; adjusted after realizing a transient sparse
  response would otherwise permanently erase previously-known-good fields
  on the very next quarterly run.

## Related notes

- [[moc-registry-fetcher]]
- [[database-schema]]
- [[fetch-strategy-and-rate-limiting]]
