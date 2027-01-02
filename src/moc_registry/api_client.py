"""Thin HTTP client for the MOC business registration API (see docs/api.md).

This is a public government API with no published rate limit or API key, so
requests are throttled client-side via a shared, process-wide rate limiter
(MOC_RATE_LIMIT_PER_SECOND) rather than relying on the server to push back.
429 responses are still honored (via Retry-After, when sent) as a backstop.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import httpx

from moc_registry.config import settings
from moc_registry.contract import ContractError

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class RateLimiter:
    """Thread-safe minimum-interval throttle, shared across every
    MocApiClient instance so concurrent worker threads collectively stay
    under `requests_per_second` -- concurrency controls how many requests
    can be in flight, this controls how fast they're actually dispatched."""

    def __init__(self, requests_per_second: float) -> None:
        self._min_interval = 1.0 / requests_per_second if requests_per_second > 0 else 0.0
        self._lock = threading.Lock()
        self._next_allowed_at = 0.0

    def wait(self) -> None:
        if self._min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            sleep_for = self._next_allowed_at - now
            if sleep_for > 0:
                time.sleep(sleep_for)
                now += sleep_for
            self._next_allowed_at = now + self._min_interval


# Shared across all MocApiClient instances/threads in this process.
_rate_limiter = RateLimiter(settings.rate_limit_per_second)


class MocApiClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int = 5,
        retry_backoff_seconds: float = 2.0,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url or settings.api_base_url,
            timeout=timeout or settings.http_timeout,
            headers={
                "User-Agent": settings.user_agent,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "MocApiClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    @staticmethod
    def _retry_after_seconds(response: httpx.Response) -> float | None:
        header = response.headers.get("Retry-After")
        if not header:
            return None
        try:
            return float(header)
        except ValueError:
            return None  # Retry-After as an HTTP-date isn't handled; fall back to backoff.

    def _request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            _rate_limiter.wait()
            try:
                response = self._client.request(method, url, **kwargs)
                response.raise_for_status()
                try:
                    return response.json()
                except ValueError:
                    raise ContractError(f"{method} {url}", ["response is not JSON"]) from None
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status not in RETRYABLE_STATUS_CODES:
                    # Moved, removed or newly protected endpoint. Other 5xx are outages.
                    if status < 500:
                        raise ContractError(f"{method} {url}", [f"HTTP {status}"]) from exc
                    raise
                last_exc = exc
                if attempt == self.max_retries:
                    break
                delay = self._retry_after_seconds(exc.response)
                if delay is None:
                    delay = self.retry_backoff_seconds * (2 ** (attempt - 1))
                time.sleep(delay)
            except httpx.TransportError as exc:
                last_exc = exc
                if attempt == self.max_retries:
                    break
                time.sleep(self.retry_backoff_seconds * (2 ** (attempt - 1)))
        assert last_exc is not None
        raise last_exc

    def search(
        self,
        txt_search: str,
        page: int = 1,
        limit: int | None = None,
        **extra_filters: Any,
    ) -> dict[str, Any]:
        """POST /front/public/search/entity -- returns the raw response body
        (status/message/data.companies/data.pagination)."""
        body = {
            "txt_search": txt_search,
            "company_type": "",
            "single_id": "",
            "status": "",
            "role_type": "",
            "role_status": "",
            "nationality": "",
            "province": "",
            "marjor_share_nationality": "",
            "date_operator": "",
            "business_objective": "",
            "main_business_activity": "",
            "date_type": "registered_date",
            "start_date": "",
            "company_sub_type": "",
            "page": page,
            "limit": limit or settings.search_page_limit,
        }
        body.update(extra_filters)
        return self._request("POST", "/front/public/search/entity", json=body)

    def get_company_detail(self, company_id: str) -> dict[str, Any]:
        """GET /front/public/search/{company_id} -- returns the raw response
        body (status/message/data). `company_id` is the source Mongo _id
        (companies.source_id), which is what the sample search/detail
        responses correlate on."""
        return self._request("GET", f"/front/public/search/{company_id}")
