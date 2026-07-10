"""Prefect flows for the quarterly MOC business registration sync.

quarterly_sync_flow is the entry point: it sweeps the search endpoint for
the full company roster (search_sync_flow), then refreshes detail --
directors, business activities, contact, employee counts -- for anything
new or stale (detail_sync_flow), recording everything in a fetch_runs row.
"""

from __future__ import annotations

from typing import Any

from prefect import flow, get_run_logger, task
from prefect.task_runners import ThreadPoolTaskRunner

from moc_registry import repository
from moc_registry.api_client import MocApiClient
from moc_registry.config import settings
from moc_registry.db import get_connection, init_db


def _ensure_success(payload: dict[str, Any], context: str) -> dict[str, Any]:
    if payload.get("status") != 1:
        raise RuntimeError(f"MOC API returned an error for {context}: {payload.get('message')!r}")
    return payload


@task(retries=2, retry_delay_seconds=15, tags=["moc-api"])
def fetch_search_page(txt_search: str, page: int, limit: int) -> dict[str, Any]:
    with MocApiClient() as client:
        payload = client.search(txt_search=txt_search, page=page, limit=limit)
    return _ensure_success(payload, f"search(txt_search={txt_search!r}, page={page})")


@task
def upsert_search_page(payload: dict[str, Any], fetch_run_id: int) -> dict[str, int]:
    companies = (payload.get("data") or {}).get("companies", [])
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    with get_connection() as conn:
        for company in companies:
            result = repository.upsert_company_from_search(conn, company, fetch_run_id)
            counts[result] += 1
    return counts


@task(retries=2, retry_delay_seconds=15, tags=["moc-api"])
def fetch_company_detail(source_id: str) -> dict[str, Any]:
    with MocApiClient() as client:
        payload = client.get_company_detail(source_id)
    return _ensure_success(payload, f"get_company_detail({source_id!r})")


@task
def upsert_company_detail_result(payload: dict[str, Any], fetch_run_id: int) -> str:
    detail = payload.get("data") or {}
    with get_connection() as conn:
        return repository.upsert_company_detail(conn, detail, fetch_run_id)


@flow(name="moc-search-sync")
def search_sync_flow(fetch_run_id: int, seed_terms: tuple[str, ...] | None = None) -> dict[str, int]:
    """Sweeps a configurable set of `txt_search` seed terms (default:
    digits + a-z) since the search endpoint has no confirmed "list
    everything" query. Dedupes naturally via the single_id primary key."""
    logger = get_run_logger()
    terms = seed_terms or settings.search_seed_terms
    totals = {"created": 0, "updated": 0, "unchanged": 0, "pages": 0}

    for term in terms:
        page = 1
        while True:
            payload = fetch_search_page(term, page, settings.search_page_limit)
            data = payload.get("data") or {}
            companies = data.get("companies", [])
            if not companies:
                break

            counts = upsert_search_page(payload, fetch_run_id)
            for key in ("created", "updated", "unchanged"):
                totals[key] += counts[key]
            totals["pages"] += 1

            pagination = data.get("pagination") or {}
            total = pagination.get("total", 0)
            fetched_so_far = page * settings.search_page_limit
            logger.info(
                "search term=%r page=%d fetched~%d/%d new=%d updated=%d unchanged=%d",
                term, page, min(fetched_so_far, total), total,
                counts["created"], counts["updated"], counts["unchanged"],
            )
            if fetched_so_far >= total:
                break
            page += 1

    logger.info("search sweep complete: %s", totals)
    return totals


@flow(name="moc-detail-sync", task_runner=ThreadPoolTaskRunner(max_workers=settings.concurrency))
def detail_sync_flow(fetch_run_id: int, limit: int | None = None) -> dict[str, int]:
    """Refreshes full detail (directors, business activities, contact,
    employee counts) for companies never detail-fetched, or stale beyond
    MOC_DETAIL_STALE_DAYS. Detail fetches run concurrently (bounded by
    MOC_CONCURRENCY); the resulting DB writes are applied sequentially."""
    logger = get_run_logger()
    with get_connection() as conn:
        pending = repository.companies_needing_detail(conn, settings.detail_stale_days, limit=limit)

    totals = {"created": 0, "updated": 0, "unchanged": 0, "errors": 0}
    futures = []
    for single_id, source_id in pending:
        if not source_id:
            logger.warning("skipping %s: no source_id on file", single_id)
            continue
        futures.append((single_id, fetch_company_detail.submit(source_id)))

    for single_id, future in futures:
        try:
            payload = future.result()
        except Exception:
            logger.exception("detail fetch failed for %s", single_id)
            totals["errors"] += 1
            continue
        result = upsert_company_detail_result(payload, fetch_run_id)
        totals[result] += 1

    logger.info("detail sync complete: %s", totals)
    return totals


@flow(name="moc-quarterly-sync")
def quarterly_sync_flow(detail_limit: int | None = None) -> None:
    logger = get_run_logger()
    init_db()

    with get_connection() as conn:
        fetch_run_id = repository.start_fetch_run(conn, {"detail_limit": detail_limit})

    try:
        search_totals = search_sync_flow(fetch_run_id)
        detail_totals = detail_sync_flow(fetch_run_id, limit=detail_limit)
        with get_connection() as conn:
            repository.finish_fetch_run(
                conn,
                fetch_run_id,
                status="success",
                pages_fetched=search_totals["pages"],
                companies_seen=(
                    search_totals["created"] + search_totals["updated"] + search_totals["unchanged"]
                ),
                companies_created=search_totals["created"],
                companies_updated=search_totals["updated"] + detail_totals["updated"],
                companies_unchanged=search_totals["unchanged"],
                errors_count=detail_totals["errors"],
            )
        logger.info("quarterly sync finished: search=%s detail=%s", search_totals, detail_totals)
    except Exception as exc:
        logger.exception("quarterly sync failed")
        with get_connection() as conn:
            repository.finish_fetch_run(conn, fetch_run_id, status="failed", error_detail=str(exc))
        raise


if __name__ == "__main__":
    quarterly_sync_flow()
