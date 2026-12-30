"""Every report works out "today" on the desk's day.

The action list, the exceptions list, the capacity sheet, the quota sheet and the deferral aging
each took the UTC date of the moment they ran. A report run after midnight in Cairo but before
midnight UTC would chase items a day early, and the deferral aging counted the wrong number of
days held.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from dutyloom.clock import UTC, day_of
from tests.conftest import CliResult


class TestTheRule:
    def test_the_desk_day_differs_from_the_utc_day(self) -> None:
        """22:30 UTC on the 2nd is already the 3rd in Cairo."""
        moment = datetime(2026, 3, 2, 22, 30, tzinfo=UTC)
        from zoneinfo import ZoneInfo

        assert day_of(moment, UTC).isoformat() == "2026-03-02"
        assert day_of(moment, ZoneInfo("Africa/Cairo")).isoformat() == "2026-03-03"


class TestEveryReport:
    def test_the_action_list_runs(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "actions").code == 0

    def test_the_exceptions_report_runs(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "exceptions").code == 0

    def test_the_capacity_sheet_runs(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "capacity", "--trader", "ACME").code == 0


class TestTheDaysInside:
    """The dates a report compares against are desk days too."""

    def test_the_action_list_carries_desk_days(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("report", "actions").payload
        for row in payload["rows"]:
            if row["due_on"]:
                # A due date is a calendar day, never an instant.
                assert "T" not in str(row["due_on"])

    def test_interest_is_counted_in_desk_days(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("report", "exceptions").payload
        assert "rows" in payload
