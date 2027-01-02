"""Runtime configuration, loaded from environment variables (optionally via a .env file)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip()


_load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    # PostgreSQL (the shared server in ../postgres). The database and its
    # owner share one name, as created by ../postgres/create-db.sh.
    db_host: str = field(default_factory=lambda: os.environ.get("MOC_DB_HOST", "localhost"))
    db_port: int = field(default_factory=lambda: int(os.environ.get("MOC_DB_PORT", "5432")))
    db_name: str = field(default_factory=lambda: os.environ.get("MOC_DB_NAME", "moc"))
    db_password: str = field(
        default_factory=lambda: os.environ.get("MOC_DB_PASSWORD", ""), repr=False
    )
    log_path: Path = field(
        default_factory=lambda: PROJECT_ROOT / os.environ.get("MOC_LOG_PATH", "data/moc_registry.log")
    )
    api_base_url: str = field(
        default_factory=lambda: os.environ.get(
            "MOC_API_BASE_URL", "https://newapi-businessregistration.moc.gov.kh"
        )
    )
    http_timeout: float = field(
        default_factory=lambda: float(os.environ.get("MOC_HTTP_TIMEOUT", "30"))
    )
    concurrency: int = field(
        default_factory=lambda: int(os.environ.get("MOC_CONCURRENCY", "3"))
    )
    # Max requests/second across all threads, enforced by a shared rate
    # limiter in api_client.py. This is the primary throttle -- concurrency
    # just lets a few requests be in flight to hide network latency, it
    # does not raise the actual dispatch rate above this cap. Kept
    # conservative since this is a public government API with no published
    # rate limit / API key.
    rate_limit_per_second: float = field(
        default_factory=lambda: float(os.environ.get("MOC_RATE_LIMIT_PER_SECOND", "2"))
    )
    search_page_limit: int = field(
        default_factory=lambda: int(os.environ.get("MOC_SEARCH_PAGE_LIMIT", "50"))
    )
    # The daily sync re-asks for registrations this many days before the last
    # successful run, because a company can be approved with an earlier date.
    daily_lookback_days: int = field(
        default_factory=lambda: int(os.environ.get("MOC_DAILY_LOOKBACK_DAYS", "30"))
    )
    # Block the run if a register's total falls by more than this fraction.
    max_total_drop: float = field(
        default_factory=lambda: float(os.environ.get("MOC_MAX_TOTAL_DROP", "0.02"))
    )
    # Mark nothing as missing if more than this fraction disappears at once.
    max_missing_fraction: float = field(
        default_factory=lambda: float(os.environ.get("MOC_MAX_MISSING_FRACTION", "0.01"))
    )
    # Companies per Prefect task, and per database commit, in the detail sync.
    detail_batch_size: int = field(
        default_factory=lambda: max(1, int(os.environ.get("MOC_DETAIL_BATCH_SIZE", "50")))
    )
    # Register (company_type) codes swept with an empty `txt_search` to
    # discover the full company roster. Confirmed against the live API
    # that company_type + empty txt_search paginates cleanly through the
    # full result set for a type (no "list everything" limitation) --
    # this replaced an earlier approach that swept digits 0-9 against
    # txt_search, which worked but wasted requests (each digit re-matched
    # overlapping id substrings across all types) and made coverage of
    # small registers depend on incidental digit matches rather than being
    # guaranteed. See form.html's company_type <select> for the source of
    # these codes.
    search_company_types: tuple[str, ...] = field(
        default_factory=lambda: ("INCORP", "SOLE_PROP", "GENE_PARNER", "FORIEGN")
    )
    user_agent: str = "moc-registry-fetcher/0.1 (+business registration sync)"

    # How often (seconds) long-running flows send a Telegram progress
    # summary. Default 1 hour.
    notify_interval_seconds: float = field(
        default_factory=lambda: float(os.environ.get("MOC_NOTIFY_INTERVAL_SECONDS", "3600"))
    )
    telegram_bot_token: str | None = field(
        default_factory=lambda: os.environ.get("TELEGRAM_BOT_TOKEN") or None
    )
    telegram_chat_id: str | None = field(
        default_factory=lambda: os.environ.get("TELEGRAM_CHAT_ID") or None
    )


settings = Settings()


def configure_file_logging(log_path: Path | None = None) -> None:
    """Mirrors flow/task logs (Prefect's run loggers propagate to the root
    logger by default) plus this package's own logging to a file, so
    output survives past the terminal a run happened to be started in."""
    path = log_path or settings.log_path
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path)
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s - %(message)s"))
    logging.getLogger().addHandler(handler)
