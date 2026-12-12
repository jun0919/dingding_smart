"""Time window maths, no Home Assistant needed."""

from datetime import datetime, time as dt_time, timedelta

import pytest

from custom_components.dingding_smart.schedule import (
    in_window,
    interval_for,
    parse_time,
)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("23:30", True),
        ("00:00", True),
        ("02:00", True),
        ("06:59", True),
        ("07:00", False),
        ("12:00", False),
        ("22:59", False),
    ],
)
def test_window_wraps_midnight(now: str, expected: bool) -> None:
    clock = dt_time.fromisoformat(now)
    assert in_window(clock, dt_time(23, 0), dt_time(7, 0)) is expected


def test_window_same_day() -> None:
    assert in_window(dt_time(9, 0), dt_time(8, 0), dt_time(18, 0)) is True
    assert in_window(dt_time(7, 59), dt_time(8, 0), dt_time(18, 0)) is False


def test_window_disabled_when_equal() -> None:
    assert in_window(dt_time(12, 0), dt_time(8, 0), dt_time(8, 0)) is False


@pytest.mark.parametrize(
    ("now", "seconds"),
    [("12:46", 3), ("23:30", 5), ("02:00", 5), ("06:59", 5), ("07:00", 3)],
)
def test_interval_switches_at_boundary(now: str, seconds: int) -> None:
    moment = datetime.fromisoformat(f"2026-12-12 {now}")
    assert interval_for(
        moment,
        day_interval=3,
        night_interval=5,
        night_start="23:00",
        night_end="07:00",
    ) == timedelta(seconds=seconds)


def test_parse_time_tolerates_short_and_bad_values() -> None:
    assert parse_time("23:00") == dt_time(23, 0)
    assert parse_time("07:00:00") == dt_time(7, 0)
    assert parse_time("not a time", "23:00:00") == dt_time(23, 0)
    assert parse_time(None, "07:00:00") == dt_time(7, 0)
