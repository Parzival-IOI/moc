---
tags: [moc-registry, prefect, api, decision]
date: 2027-01-02
project: moc-registry
status: implemented
---

# Daily sync, API change check, disappeared companies

Follows [[moc-registry-fetcher]]; replaces the quarterly-only schedule and the
seed-term sweep described in [[fetch-strategy-and-rate-limiting]].

## Context

A quarterly full scrape reports new companies up to three months late, nothing
noticed a changed API, and removed companies looked like any other.

## Decisions

- **Daily sync** by registration date (`GTE`), overlapping 30 days to catch
  backdated approvals. Detail only for new companies.
- **Quarterly sync** stays the full refresh and the only place companies are
  marked `missing_since`.
- **Any API difference blocks the run**, including new fields. Chosen over
  warn-and-continue so that no unreviewed data is written.
- **Disappearance needs two signals**: absent from a complete sweep and
  "Company not found" on detail.

## Consequences

- One unusual record with an unknown field stops a run until it is added to
  `contract.py`. A stopped quarterly run resumes on the next start.
- Changes to existing companies are seen quarterly, not daily.

## Observed API behaviour (2027-01-02)

- An unreadable `start_date` is ignored and the whole register is returned.
- `limit=200`, and an empty `company_type` with no date filter, timed out.
- Unknown detail id: HTTP 200, `status: -1`, "Company not found".

See also [[api]], [[data-merge-strategy]].
