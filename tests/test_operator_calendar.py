"""The desk's calendar, not UTC's.

A receipt taken at 23:30 in Cairo is 21:30 UTC, and a facility that runs out at 23:00 in Cairo is
still open in UTC. Every rule that asks what day it is - an age, a deadline, a duplicate, a
"today" - now asks the operator's calendar, and these tests pin the difference.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from dutyloom.clock import UTC, day_of, day_window
from dutyloom.config import Settings
from dutyloom.errors import DutyloomError, ErrorCode


def _cairo() -> object:
    from zoneinfo import ZoneInfo

    return ZoneInfo("Africa/Cairo")


class TestTheHelper:
    def test_an_evening_instant_is_the_next_day_in_cairo(self) -> None:
        instant = datetime(2026, 3, 1, 22, 30, tzinfo=UTC)
        assert day_of(instant, UTC).isoformat() == "2026-03-01"
        assert day_of(instant, _cairo()).isoformat() == "2026-03-02"  # type: ignore[arg-type]

    def test_the_window_starts_and_ends_on_the_desks_midnight(self) -> None:
        start, end = day_window(datetime(2026, 3, 2).date(), _cairo())  # type: ignore[arg-type]
        assert start.hour == 22
        assert start.day == 1
        assert end - start == timedelta(days=1)

    def test_a_naive_instant_is_refused(self) -> None:
        with pytest.raises(ValueError):
            day_of(datetime(2026, 3, 1, 22, 30))

    def test_the_timezone_is_a_setting(self) -> None:
        settings = Settings.from_env({"DUTYLOOM_ACTOR": "tester", "DUTYLOOM_TZ": "Africa/Cairo"})
        assert settings.tz().utcoffset(None) == _cairo().utcoffset(None)  # type: ignore[attr-defined]

    def test_an_unknown_timezone_is_refused(self) -> None:
        settings = Settings.from_env({"DUTYLOOM_ACTOR": "tester", "DUTYLOOM_TZ": "Mars/Olympus"})
        with pytest.raises(DutyloomError) as caught:
            settings.tz()
        assert caught.value.code is ErrorCode.CONFIG_INVALID

    def test_the_default_calendar_is_utc(self) -> None:
        settings = Settings.from_env({"DUTYLOOM_ACTOR": "tester"})
        assert settings.tz().utcoffset(None) == UTC.utcoffset(None)
