"""Telegram progress notifications for long-running flows.

Best-effort only: a notification failure (or missing config) never raises,
so it can't take down a multi-hour sync flow.
"""

from __future__ import annotations

import logging

import httpx

from moc_registry.config import settings

logger = logging.getLogger(__name__)


def send_telegram_message(text: str) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={
                "chat_id": settings.telegram_chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Telegram notification failed: %s", exc)


def format_duration(seconds: float) -> str:
    if seconds == float("inf") or seconds < 0:
        return "n/a"
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h{minutes:02d}m"
    if minutes:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"
