"""Disabled-by-default stub for local URL fetching (OFF for strict offline privacy guarantee)."""

from __future__ import annotations

from typing import Any


def fetch_url_disabled(url: str, *, enabled: bool = False) -> dict[str, Any]:
    if not enabled:
        return {
            "ok": False,
            "message": "URL Fetcher is OFF by default to guarantee 100% offline operation. Enable it explicitly in Settings if needed.",
            "url": url,
        }
    return {"ok": False, "message": "URL fetcher intentionally restricted in offline build.", "url": url}
