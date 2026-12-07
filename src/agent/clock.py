"""App clock. Every date and time in the app comes from here, in Asia/Singapore.

``APP_NOW`` fixes the clock (default 2026-11-27 12:00 SGT) so the fixture
booking date is "today". Set ``APP_NOW=real`` to use the real time.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from agent.config import get_settings

TZ = ZoneInfo("Asia/Singapore")


def now() -> datetime:
    """Return the current app time as an aware datetime in Asia/Singapore."""
    raw = get_settings().app_now
    if raw.strip().lower() == "real":
        return datetime.now(TZ)
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=TZ)
    return parsed.astimezone(TZ)


def today() -> date:
    """Return today's date in Asia/Singapore."""
    return now().date()
