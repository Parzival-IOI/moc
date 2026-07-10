---
tags: [prefect, api, rate-limiting, moc-registry]
date: 2026-07-10
project: moc-registry
status: implemented
---

# Fetch Strategy & Rate Limiting

Part of [[moc-registry-fetcher]]. Flow code lives in `src/moc_registry/flows.py`,
HTTP client in `src/moc_registry/api_client.py`.

## Discovering the full company roster

The search endpoint (`POST /front/public/search/entity`) requires a
non-trivial `txt_search` and has no confirmed "list everything" query
(see [[api]]). `search_sync_flow` works around this by sweeping a
configurable seed-term list against `txt_search` — default `0-9a-z`
(`search_seed_terms` in `config.py`) — paginating each term until
`pagination.total` is exhausted. Every company hit is upserted into
`companies`, keyed by `single_id`, so results across overlapping seed terms
dedupe naturally. If registry coverage ever looks incomplete, widen the seed list.

## Prefect flow structure

- `search_sync_flow` — the seed-term sweep described above.
- `detail_sync_flow` — refreshes full detail (directors, business
  activities, contact, employee counts) for companies that are new
  (`detail_fetched = 0`) or stale beyond `MOC_DETAIL_STALE_DAYS` (default
  90, i.e. the quarterly cadence). Detail fetches run concurrently via
  `.submit()` under a `ThreadPoolTaskRunner`; the resulting DB writes are
  applied sequentially to avoid concurrent SQLite writers.
- `quarterly_sync_flow` — the entry point. Opens a `fetch_runs` row, runs
  the two flows above, closes out the `fetch_runs` row with final counts.
  Deployed on a quarterly cron (`0 0 1 1,4,7,10 *`) via `deploy.py`.

## Rate limiting

This is a public government API with no published rate limit and no API
key, so the client throttles itself rather than waiting to be told to slow
down:

- `api_client.RateLimiter` is a single **shared, thread-safe** limiter —
  one instance at module scope, used by every `MocApiClient` across every
  worker thread — that caps total dispatch rate to
  `MOC_RATE_LIMIT_PER_SECOND` (default 2 req/s). This is the real throttle.
- `MOC_CONCURRENCY` (default 3) only controls how many requests can be *in
  flight* at once, to hide network latency — it does not raise the
  dispatch rate above the limiter's cap. (Initially defaulted to 4; dropped
  to 3 alongside adding the explicit rate limiter.)
- Retryable errors (429, 5xx, connection failures) retry with exponential
  backoff inside `MocApiClient._request`, honoring a `Retry-After` header
  on 429 responses when the server sends one.
- Prefect-level task retries (`fetch_search_page`, `fetch_company_detail`)
  are a coarse outer safety net (2 retries, 15s delay) on top of the
  client's own finer-grained retry/backoff — not compounded aggressively,
  since the client already retries 5x internally.

Both `MOC_CONCURRENCY` and `MOC_RATE_LIMIT_PER_SECOND` are `.env`-configurable;
raise them only after confirming the API tolerates it.

## Related notes

- [[moc-registry-fetcher]]
- [[database-schema]]
- [[data-merge-strategy]]
