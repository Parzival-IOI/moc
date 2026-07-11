"""Deploys quarterly_sync_flow on a quarterly cron schedule.

Run with `python -m moc_registry.deploy` (or `uv run python -m moc_registry.deploy`).
Requires a running Prefect server/worker, or PREFECT_API_URL pointed at
Prefect Cloud, to actually execute on schedule -- this process itself blocks
and serves the flow.
"""

from __future__ import annotations

from moc_registry.config import configure_file_logging
from moc_registry.flows import quarterly_sync_flow

# Midnight on the 1st of January, April, July, October.
QUARTERLY_CRON = "0 0 1 1,4,7,10 *"

if __name__ == "__main__":
    configure_file_logging()
    quarterly_sync_flow.serve(
        name="moc-quarterly-sync",
        cron=QUARTERLY_CRON,
    )
