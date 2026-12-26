# moc-registry

Pulls Cambodia's Ministry of Commerce business registration data (see
`docs/api.md`) into PostgreSQL (the shared server in `../postgres`) via a Prefect pipeline, and
re-syncs it quarterly, tracking what changed between runs.

## Setup

```bash
uv sync
cp .env.example .env   # set MOC_DB_PASSWORD, adjust other MOC_* settings if needed
docker network create dbnet                           # once
(cd ../postgres && docker compose up -d && ./create-db.sh moc)   # same password
uv run python -m moc_registry.db   # creates the tables from schema.sql
```

## Running a sync manually

```bash
uv run python -m moc_registry.flows
```

This runs `quarterly_sync_flow`: it sweeps the search endpoint across a
seed-term list (`MOC_SEARCH_PAGE_LIMIT` per page) to discover the full
company roster, then fetches full detail (directors, business activities,
contact, employee counts) for any company that's new or hasn't been
detail-synced in `MOC_DETAIL_STALE_DAYS` (default 90).

Each run is recorded in `fetch_runs`, and any change to a tracked field
(status, name, address, contact, employee counts) is logged to
`company_history`. Directors and business activities are kept as
slowly-changing-dimension history in `company_directors` /
`company_business_activities` (`is_current = 1` = the active roster).

### Rate limiting

The MOC API is public with no published rate limit or API key, so the
client throttles itself rather than relying on the server to push back:
`api_client.RateLimiter` is a single shared, thread-safe limiter (across all
concurrent detail-fetch threads) that caps total dispatch rate to
`MOC_RATE_LIMIT_PER_SECOND` (default 2 req/s); `MOC_CONCURRENCY` (default 3)
just controls how many requests can be in flight to hide latency, it does
not raise the dispatch rate above that cap. Retryable errors (429, 5xx,
connection failures) are retried with exponential backoff, honoring a
`Retry-After` header on 429s when the server sends one. Adjust both env
vars in `.env` if you've confirmed the API tolerates more.

### Merging with previously-scraped data

Every quarterly run merges into what's already on file rather than
replacing it:

- `companies` is upserted by `single_id` — existing rows are updated in
  place, not replaced. If a field comes back null/empty in a given fetch
  (the API can return sparse payloads) but a non-empty value is already on
  file, the existing value is kept rather than being overwritten with
  null — see `_coalesce_with_existing` in `repository.py`. Only a genuine
  non-empty-to-different-non-empty change is treated as an update.
- `company_directors` / `company_business_activities` are SCD2: a director
  or activity missing from the *this* run's list isn't deleted, its row is
  closed out (`is_current = 0`, `valid_to` set) so history is preserved;
  unchanged rows aren't touched at all.
- A company that isn't re-discovered by a given run's search sweep (e.g. it
  falls outside the seed-term coverage that run) simply keeps its last
  known state — nothing is deleted on the theory that it's gone missing.

### Telegram progress notifications

Both `search_sync_flow` and `detail_sync_flow` send Telegram messages if
`TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` are set in `.env` (skipped
silently, never fails the flow, if either is unset):

- **`search_sync_flow`**: a config summary at start (seed terms, page
  limit, rate limit); a summary each time a seed term finishes (that
  term's total record count, new/updated/unchanged, an updated ETA for the
  remaining terms); an hourly heartbeat in between if a single term takes
  longer than that; and a final summary when the whole sweep completes.
- **`detail_sync_flow`**: a start summary (how many companies are pending
  detail); an hourly summary (processed/total, created/updated/unchanged/
  errors, ETA); and a final completion summary.

Notification cadence is `MOC_NOTIFY_INTERVAL_SECONDS` (default 3600 = 1h).

## Scheduling the quarterly run

```bash
uv run python -m moc_registry.deploy
```

This calls `quarterly_sync_flow.serve(cron="0 0 1 1,4,7,10 *")` and blocks,
executing the flow on that schedule. It talks to a Prefect server (local
ephemeral by default, or `PREFECT_API_URL` if pointed at Prefect Cloud /
a self-hosted server) — run it under a process supervisor (systemd, tmux,
Docker, etc.) for it to actually fire on schedule unattended.

## Database schema

| Table | Purpose |
|---|---|
| `companies` | Current known state, one row per `single_id` (the stable registration number). |
| `company_history` | Append-only log of tracked-field changes between runs. |
| `company_directors` | SCD2 history of each company's director roster. |
| `company_business_activities` | SCD2 history of each company's declared business activities. |
| `fetch_runs` | One row per pipeline execution, with counts and status. |

See `src/moc_registry/schema.sql` for the full DDL.

## Notes / assumptions

- The search endpoint (`POST /front/public/search/entity`) requires a
  non-trivial `txt_search` and has no confirmed "list everything" query, so
  the search sweep iterates a seed-term list (`search_seed_terms` in
  `config.py`, default digits `0-9` — near-exhaustive on their own since
  they match numeric `single_id` substrings; the `a-z` letter sweep was
  dropped after confirming it found no new companies). If registry
  coverage ever looks incomplete, widen this list.
- The detail endpoint (`GET /front/public/search/{company_id}`) is called
  with the source Mongo `_id` (stored as `companies.source_id`), not
  `single_id` — confirmed against the live API.
- Geography (province/district/commune/village) is stored denormalized
  (code + English/Khmer name inline on `companies`/`company_directors`)
  rather than as separate lookup tables, since the API already sends it
  fully denormalized on every record and village codes aren't globally
  unique.
