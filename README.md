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
uv run python -m moc_registry.flows daily       # recently registered companies
uv run python -m moc_registry.flows quarterly   # everything
```

| | Daily | Quarterly |
|---|---|---|
| Searches | registered since 30 days before the last good run | every company |
| Fetches detail for | companies that have none yet | every company found |
| Marks disappeared companies | no | yes |

Daily and quarterly runs never overlap: a daily run skips while another run is
active. Detail already refreshed in the current quarter is skipped, so running
a stopped quarterly sync again resumes it.

Each run is recorded in `fetch_runs`, and changes to tracked fields are logged
to `company_history`. Directors and business activities are kept as history in
`company_directors` / `company_business_activities` (`is_current = 1` = now).

Details are fetched in batches (`MOC_DETAIL_BATCH_SIZE`, default 50). Each
batch is one Prefect task and is saved when it finishes, so a stopped run
continues with the remaining companies next time. If three batches in a row
fail completely, the run stops.

For a small test run, start `moc-quarterly-sync` from the Prefect UI ("Custom
run") with `detail_limit` = 20 and `search_max_pages` = 1.
A run with `search_max_pages` marks nothing as disappeared.

### API change check

Before each run, and on every response before it is written, the API is
compared with the baseline in `src/moc_registry/contract.py`: fields and their
types, core values, and whether the register, date and page parameters still
work. On a difference the run stops, `fetch_runs.status` is `blocked` and a
Telegram message names it. What was written before the difference stays.

If the change is harmless (for example a new field), add it to `contract.py`
and rebuild. If a register really did shrink by more than 2%, raise
`MOC_MAX_TOTAL_DROP` for one run.

### Disappeared companies

After a complete quarterly sweep, a company that was not returned and whose
detail page says "Company not found" gets `companies.missing_since`. Nothing is
deleted, and the mark is cleared if the company reappears. If more than 1%
look missing at once, nothing is marked and you get an alert.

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

Every run merges into what's already on file rather than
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

### Telegram notifications

Sent if `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` are set in `.env`: the new
companies after each daily run, start, progress (at most one per
`MOC_NOTIFY_INTERVAL_SECONDS`) and completion of a quarterly run, and an alert
when a run is blocked or fails. A failed notification never fails a run.

## Scheduling

```bash
uv run python -m moc_registry.deploy
```

This registers both schedules (UTC) in the `moc-pool` work pool, creating the
pool if needed, and then runs that pool's worker, which executes them: daily at
01:00, and quarterly at 00:00 on 1 January, April, July and October. To pause
them, pause the pool: a paused schedule is switched back on when the container
restarts. It needs a Prefect server (`PREFECT_API_URL`) and must keep running.
With Docker: `docker compose up -d --build`.

## Tests

```bash
MOC_TEST_DB_NAME=moc_test MOC_DB_PASSWORD=... uv run python -m unittest discover tests
```

Needs a PostgreSQL database and user of that name. Its tables are dropped.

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

- The search endpoint is swept per register (`search_company_types` in
  `config.py`) with an empty `txt_search`.
- The date filter is `date_operator: GTE` with `start_date`. The API silently
  ignores a date it cannot read, which is why results are checked.
- The detail endpoint (`GET /front/public/search/{company_id}`) is called
  with the source Mongo `_id` (stored as `companies.source_id`), not
  `single_id` — confirmed against the live API.
- Geography (province/district/commune/village) is stored denormalized
  (code + English/Khmer name inline on `companies`/`company_directors`)
  rather than as separate lookup tables, since the API already sends it
  fully denormalized on every record and village codes aren't globally
  unique.
