"""Runtime configuration, loaded from environment variables (optionally via a .env file)."""

from __future__ import annotations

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
    db_path: Path = field(
        default_factory=lambda: PROJECT_ROOT / os.environ.get("MOC_DB_PATH", "data/moc.db")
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
    detail_stale_days: int = field(
        default_factory=lambda: int(os.environ.get("MOC_DETAIL_STALE_DAYS", "90"))
    )
    # Seed terms swept against `txt_search` to discover the full company
    # roster, since the search endpoint has no confirmed "list everything"
    # query. Covers digits and letters, plus a couple of multi-digit terms
    # ("000", "50") to catch companies matched by numeric substrings in
    # their name/ID that single digits alone might miss; adjust if coverage
    # looks incomplete (compare sum of per-term pagination.total against
    # the registry size).
    search_seed_terms: tuple[str, ...] = field(
        default_factory=lambda: tuple("0123456789abcdefghijklmnopqrstuvwxyz")
    )
    user_agent: str = "moc-registry-fetcher/0.1 (+quarterly business registration sync)"


settings = Settings()
