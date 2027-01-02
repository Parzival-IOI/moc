"""Prefect flows for the MOC business registration sync.

daily_sync_flow fetches recently registered companies. quarterly_sync_flow
sweeps every register, refreshes all detail and marks companies that have
disappeared. Both first check the API against contract.py, and stop with a
Telegram alert, writing nothing further, if it has changed.
"""

from __future__ import annotations

import json
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any, Callable, Iterator

from prefect import flow, get_run_logger, task
from prefect.task_runners import ThreadPoolTaskRunner

from moc_registry import contract, repository
from moc_registry.api_client import MocApiClient
from moc_registry.config import configure_file_logging, settings
from moc_registry.contract import ContractError
from moc_registry.db import connect, get_connection, init_db
from moc_registry.notify import format_duration, send_telegram_message

# Detail requests are submitted in batches so that a blocked run stops within
# one batch instead of finishing everything already queued.
DETAIL_BATCH = 50
# PostgreSQL advisory lock held for the length of a run.
RUN_LOCK_ID = 0x6D6F63


@task(retries=2, retry_delay_seconds=15, tags=["moc-api"])
def fetch_search_page(
    company_type: str, page: int, limit: int, start_date: str | None = None
) -> dict[str, Any]:
    filters = {"date_operator": "GTE", "start_date": start_date} if start_date else {}
    with MocApiClient() as client:
        return client.search(
            txt_search="", page=page, limit=limit, company_type=company_type, **filters
        )


@task
def upsert_search_page(payload: dict[str, Any], fetch_run_id: int) -> dict[str, Any]:
    counts: dict[str, Any] = {"created": 0, "updated": 0, "unchanged": 0, "new_names": []}
    with get_connection() as conn:
        for company in payload["data"]["companies"]:
            result = repository.upsert_company_from_search(conn, company, fetch_run_id)
            counts[result] += 1
            if result == "created":
                counts["new_names"].append(company.get("name_en") or company.get("name_kh"))
    return counts


@task(retries=2, retry_delay_seconds=15, tags=["moc-api"])
def fetch_company_detail(source_id: str) -> dict[str, Any]:
    with MocApiClient() as client:
        return client.get_company_detail(source_id)


@task
def upsert_company_detail_result(payload: dict[str, Any], fetch_run_id: int) -> str:
    with get_connection() as conn:
        return repository.upsert_company_detail(conn, payload["data"], fetch_run_id)


def _progress_notifier() -> Callable[[str], None]:
    """Sends at most one message per MOC_NOTIFY_INTERVAL_SECONDS."""
    last = time.monotonic()

    def notify(text: str) -> None:
        nonlocal last
        if time.monotonic() - last >= settings.notify_interval_seconds:
            send_telegram_message(text)
            last = time.monotonic()

    return notify


@flow(name="moc-search-sync")
def search_sync_flow(fetch_run_id: int, start_date: str | None = None) -> dict[str, Any]:
    """Pages through every register, optionally only companies registered on
    or after `start_date`. Each page is validated before it is written."""
    logger = get_run_logger()
    totals: dict[str, Any] = {
        "created": 0, "updated": 0, "unchanged": 0, "pages": 0, "new_names": [], "incomplete": [],
    }
    notify = _progress_notifier()
    run_start = time.monotonic()

    for company_type in settings.search_company_types:
        page = 1
        seen: set[str] = set()
        reported: list[int] = []
        while True:
            payload = fetch_search_page(company_type, page, settings.search_page_limit, start_date)
            contract.check_search(
                payload, company_type=company_type, page=page, start_date=start_date
            )
            total = payload["data"]["pagination"]["total"]
            reported.append(total)
            companies = payload["data"]["companies"]
            if not companies:
                break

            counts = upsert_search_page(payload, fetch_run_id)
            for key in ("created", "updated", "unchanged", "new_names"):
                totals[key] += counts[key]
            totals["pages"] += 1
            seen.update(c["_id"] for c in companies)
            logger.info(
                "search company_type=%r page=%d fetched=%d/%d new=%d updated=%d",
                company_type, page, len(seen), total, counts["created"], counts["updated"],
            )
            notify(
                "⏱ <b>search progress</b>\n"
                f"elapsed: <code>{format_duration(time.monotonic() - run_start)}</code>\n"
                f"{company_type}: <code>{len(seen)}</code>/<code>{total}</code>, "
                f"new so far: <code>{totals['created']}</code>"
            )
            if page * settings.search_page_limit >= total:
                break
            page += 1

        # The register can change slightly while it is being paged.
        expected = min(reported[0], reported[-1])
        if len(seen) < expected - max(2, expected // 1000):
            totals["incomplete"].append(f"{company_type} {len(seen)}/{expected}")

    logger.info(
        "search sweep complete: created=%d updated=%d unchanged=%d",
        totals["created"], totals["updated"], totals["unchanged"],
    )
    return totals


@flow(name="moc-detail-sync", task_runner=ThreadPoolTaskRunner(max_workers=settings.concurrency))  # type: ignore[arg-type]
def detail_sync_flow(fetch_run_id: int, pending: list[tuple[str, str]]) -> dict[str, int]:
    """Fetches full detail for the given (single_id, source_id) pairs.
    Requests run concurrently; writes are applied one at a time."""
    logger = get_run_logger()
    totals = {"created": 0, "updated": 0, "unchanged": 0, "errors": 0}
    notify = _progress_notifier()
    run_start = time.monotonic()
    pending = [(single_id, source_id) for single_id, source_id in pending if source_id]

    for offset in range(0, len(pending), DETAIL_BATCH):
        batch = pending[offset : offset + DETAIL_BATCH]
        futures = [(s, i, fetch_company_detail.submit(i)) for s, i in batch]
        failed = 0
        for single_id, source_id, future in futures:
            try:
                payload = future.result()
            except ContractError:
                raise
            except Exception:
                logger.exception("detail fetch failed for %s", single_id)
                failed += 1
                continue
            if contract.is_not_found(payload):
                logger.warning("%s is listed but has no detail page", single_id)
                failed += 1
                continue
            contract.check_detail(payload, source_id=source_id)
            totals[upsert_company_detail_result(payload, fetch_run_id)] += 1

        totals["errors"] += failed
        if len(batch) >= 10 and failed == len(batch):
            raise RuntimeError(f"all {failed} detail requests in a batch failed")

        done = offset + len(batch)
        elapsed = time.monotonic() - run_start
        notify(
            "⏱ <b>detail progress</b>\n"
            f"processed: <code>{done}</code>/<code>{len(pending)}</code>, "
            f"errors: <code>{totals['errors']}</code>\n"
            f"est. time remaining: <code>{format_duration(elapsed / done * (len(pending) - done))}</code>"
        )

    logger.info("detail sync complete: %s", totals)
    return totals


def _mark_disappeared(fetch_run_id: int, seen_since: str) -> int:
    """Call only after a complete sweep. A company is marked missing when the
    sweep did not return it and its detail page says it does not exist."""
    logger = get_run_logger()
    with get_connection() as conn:
        candidates = repository.companies_not_seen_since(
            conn, seen_since, settings.search_company_types
        )
        known = repository.count_companies(conn)

    if len(candidates) > max(5, known * settings.max_missing_fraction):
        send_telegram_message(
            "⚠️ <b>Nothing marked missing</b>\n"
            f"<code>{len(candidates)}</code> of <code>{known}</code> companies were not returned, "
            "which is too many to trust. Check the API before raising MOC_MAX_MISSING_FRACTION."
        )
        return 0

    marked = 0
    for single_id, source_id in candidates:
        if not source_id:
            continue
        payload = fetch_company_detail(source_id)
        if contract.is_not_found(payload):
            with get_connection() as conn:
                repository.mark_missing(conn, single_id, fetch_run_id)
            marked += 1
        else:
            contract.check_detail(payload, source_id=source_id)
            logger.warning("%s was not in the sweep but still exists", single_id)
    return marked


@contextmanager
def _run_lock(wait: bool) -> Iterator[bool]:
    """Keeps daily and quarterly runs from overlapping, which would double
    the request rate. The lock is released when the connection closes."""
    with connect(autocommit=True) as conn:
        if wait:
            conn.execute("SELECT pg_advisory_lock(%s)", (RUN_LOCK_ID,))
            yield True
        else:
            row = conn.execute("SELECT pg_try_advisory_lock(%s)", (RUN_LOCK_ID,)).fetchone()
            yield row[0]


def _preflight() -> dict[str, int]:
    with MocApiClient() as client:
        return contract.preflight(client, settings.search_company_types, settings.search_page_limit)


@contextmanager
def _fetch_run(mode: str) -> Iterator[tuple[int, dict[str, Any] | None, dict[str, Any]]]:
    """Records a run in fetch_runs, after checking the API. Yields the run id,
    the previous successful run, and a dict of counters to fill in."""
    logger = get_run_logger()
    with get_connection() as conn:
        previous = repository.last_successful_run(conn)
        fetch_run_id = repository.start_fetch_run(conn, {"mode": mode})
    counters: dict[str, Any] = {}

    def finish(status: str, **extra: Any) -> None:
        with get_connection() as conn:
            repository.finish_fetch_run(conn, fetch_run_id, status=status, **counters, **extra)

    try:
        register_totals = _preflight()
        if previous:
            contract.check_totals(
                register_totals, json.loads(previous["register_totals"]), settings.max_total_drop
            )
        counters["register_totals"] = json.dumps(register_totals)
        yield fetch_run_id, previous, counters
    except ContractError as exc:
        logger.error("API contract check failed: %s", exc)
        finish("blocked", error_detail=str(exc))
        problems = "\n".join(f"• {escape(p)}" for p in exc.problems[:15])
        send_telegram_message(
            f"\U0001f6a8 <b>MOC API changed, {mode} sync stopped</b>\n"
            f"run <code>{fetch_run_id}</code>, {escape(exc.context)}\n{problems}"
        )
        raise
    except Exception as exc:
        logger.exception("%s sync failed", mode)
        finish("failed", error_detail=str(exc))
        send_telegram_message(
            f"❌ <b>MOC {mode} sync failed</b>\n"
            f"run <code>{fetch_run_id}</code>: <code>{escape(str(exc)[:500])}</code>"
        )
        raise
    else:
        finish("success")


def _search_counters(search: dict[str, Any], detail: dict[str, int]) -> dict[str, int]:
    return {
        "pages_fetched": search["pages"],
        "companies_seen": search["created"] + search["updated"] + search["unchanged"],
        "companies_created": search["created"],
        "companies_updated": search["updated"] + detail["updated"],
        "companies_unchanged": search["unchanged"],
        "errors_count": detail["errors"],
    }


@flow(name="moc-daily-sync")
def daily_sync_flow() -> None:
    """Fetches companies registered since shortly before the last good run."""
    init_db()
    with _run_lock(wait=False) as acquired:
        if not acquired:
            get_run_logger().warning("another sync is running, skipping the daily run")
            return
        with _fetch_run("daily") as (fetch_run_id, previous, counters):
            since = (
                datetime.fromisoformat(previous["started_at"])
                if previous
                else datetime.now(timezone.utc)
            )
            start_date = (since - timedelta(days=settings.daily_lookback_days)).date().isoformat()

            search = search_sync_flow(fetch_run_id, start_date=start_date)
            with get_connection() as conn:
                pending = repository.new_companies_needing_detail(
                    conn, contract.day_before(start_date)
                )
            detail = detail_sync_flow(fetch_run_id, pending)
            counters.update(_search_counters(search, detail))
            if search["incomplete"]:
                raise RuntimeError(f"incomplete sweep: {', '.join(search['incomplete'])}")

            names = "".join(f"\n• {escape(str(n))}" for n in search["new_names"][:20])
            more = len(search["new_names"]) - 20
            send_telegram_message(
                "\U0001f195 <b>MOC daily sync</b>\n"
                f"new companies: <code>{search['created']}</code> (registered from {start_date})"
                f"{names}" + (f"\n…and {more} more" if more > 0 else "") +
                (f"\ndetail errors: <code>{detail['errors']}</code>" if detail["errors"] else "")
            )


@flow(name="moc-quarterly-sync")
def quarterly_sync_flow() -> None:
    """Sweeps everything, refreshes detail and marks disappeared companies.
    Detail already refreshed this quarter is skipped, so a stopped run resumes
    where it left off."""
    init_db()
    with _run_lock(wait=True):
        with _fetch_run("quarterly") as (fetch_run_id, _previous, counters):
            run_start = time.monotonic()
            now = datetime.now(timezone.utc)
            seen_since = now.isoformat(timespec="seconds")
            quarter_start = datetime(
                now.year, 3 * ((now.month - 1) // 3) + 1, 1, tzinfo=timezone.utc
            ).isoformat(timespec="seconds")
            send_telegram_message(
                f"\U0001f50d <b>quarterly sync started</b> (run <code>{fetch_run_id}</code>)"
            )

            search = search_sync_flow(fetch_run_id)
            if search["incomplete"]:
                raise RuntimeError(f"incomplete sweep: {', '.join(search['incomplete'])}")
            missing = _mark_disappeared(fetch_run_id, seen_since)
            with get_connection() as conn:
                pending = repository.seen_companies_needing_detail(conn, seen_since, quarter_start)
            detail = detail_sync_flow(fetch_run_id, pending)
            counters.update(_search_counters(search, detail))

            send_telegram_message(
                "\U0001f3c1 <b>quarterly sync complete</b>\n"
                f"elapsed: <code>{format_duration(time.monotonic() - run_start)}</code>\n"
                f"new: <code>{search['created']}</code>, changed: "
                f"<code>{counters['companies_updated']}</code>, disappeared: <code>{missing}</code>, "
                f"detail errors: <code>{detail['errors']}</code>"
            )


if __name__ == "__main__":
    import sys

    configure_file_logging()
    flows = {"daily": daily_sync_flow, "quarterly": quarterly_sync_flow}
    flows[sys.argv[1] if len(sys.argv) > 1 else "daily"]()
