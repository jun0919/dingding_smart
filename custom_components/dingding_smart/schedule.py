"""Polling schedule maths, kept free of Home Assistant imports.

``coordinator.py`` calls into here; keeping it dependency free means the time
window logic can be unit tested without booting Home Assistant.
"""

from __future__ import annotations

from datetime import datetime, time as dt_time
from datetime import timedelta

DEFAULT_DAY_INTERVAL = 3
DEFAULT_NIGHT_INTERVAL = 5
DEFAULT_NIGHT_START = "23:00:00"
DEFAULT_NIGHT_END = "07:00:00"


def parse_time(value: object, fallback: str = DEFAULT_NIGHT_START) -> dt_time:
    """Parse "HH:MM" / "HH:MM:SS" (or a time) into a time object."""
    if isinstance(value, dt_time):
        return value
    text = str(value or fallback)
    try:
        return dt_time.fromisoformat(text)
    except ValueError:
        return dt_time.fromisoformat(fallback)


def in_window(now: dt_time, start: dt_time, end: dt_time) -> bool:
    """True when ``now`` falls inside ``[start, end)``, wrapping past midnight."""
    if start == end:
        return False
    if start < end:
        return start <= now < end
    return now >= start or now < end


def interval_for(
    now: datetime,
    *,
    day_interval: int = DEFAULT_DAY_INTERVAL,
    night_interval: int = DEFAULT_NIGHT_INTERVAL,
    night_start: str | dt_time = DEFAULT_NIGHT_START,
    night_end: str | dt_time = DEFAULT_NIGHT_END,
) -> timedelta:
    """Poll interval that applies at ``now``."""
    start = parse_time(night_start)
    end = parse_time(night_end)
    if in_window(now.time(), start, end):
        return timedelta(seconds=max(1, int(night_interval)))
    return timedelta(seconds=max(1, int(day_interval)))
