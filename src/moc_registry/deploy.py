"""Serves the daily and quarterly syncs on their cron schedules.

Run with `python -m moc_registry.deploy` (or `uv run python -m moc_registry.deploy`).
Requires a running Prefect server/worker, or PREFECT_API_URL pointed at
Prefect Cloud, to actually execute on schedule -- this process itself blocks
and serves the flows.
"""

from __future__ import annotations

from prefect import serve

from moc_registry.config import configure_file_logging
from moc_registry.flows import daily_sync_flow, quarterly_sync_flow

# Midnight on the 1st of January, April, July, October.
QUARTERLY_CRON = "0 0 1 1,4,7,10 *"
# 01:00 every day. Skips itself while a quarterly run is still going.
DAILY_CRON = "0 1 * * *"

if __name__ == "__main__":
    configure_file_logging()
    serve(
        quarterly_sync_flow.to_deployment(name="moc-quarterly-sync", cron=QUARTERLY_CRON),
        daily_sync_flow.to_deployment(name="moc-daily-sync", cron=DAILY_CRON),
    )
