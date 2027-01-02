"""Registers the daily and quarterly syncs in a Prefect work pool and runs its worker.

Run with `python -m moc_registry.deploy` (or `uv run python -m moc_registry.deploy`).
Requires a running Prefect server (PREFECT_API_URL). This process becomes the
worker, so it must keep running for the schedules to be executed.
"""

from __future__ import annotations

import os

from prefect.client.orchestration import get_client
from prefect.client.schemas.actions import WorkPoolCreate
from prefect.exceptions import ObjectAlreadyExists

from moc_registry.config import PROJECT_ROOT
from moc_registry.flows import daily_sync_flow, quarterly_sync_flow

# Midnight UTC on the 1st of January, April, July, October.
QUARTERLY_CRON = "0 0 1 1,4,7,10 *"
# 01:00 UTC every day. Skips itself while a quarterly run is still going.
DAILY_CRON = "0 1 * * *"
WORK_POOL = "moc-pool"

if __name__ == "__main__":
    with get_client(sync_client=True) as client:
        try:
            client.create_work_pool(WorkPoolCreate(name=WORK_POOL, type="process"))
        except ObjectAlreadyExists:
            pass
    for sync_flow, name, cron in (
        (quarterly_sync_flow, "moc-quarterly-sync", QUARTERLY_CRON),
        (daily_sync_flow, "moc-daily-sync", DAILY_CRON),
    ):
        sync_flow.from_source(
            source=str(PROJECT_ROOT),
            entrypoint=f"src/moc_registry/flows.py:{sync_flow.fn.__name__}",
        ).deploy(name=name, work_pool_name=WORK_POOL, cron=cron, ignore_warnings=True)
    # Two slots, so a daily run can start and skip itself during a quarterly run
    # instead of queueing behind it. The run lock in flows.py prevents overlap.
    os.execvp("prefect", ["prefect", "worker", "start", "--pool", WORK_POOL, "--limit", "2"])
