"""``report deadlines``: every dated obligation in one horizon.

The dates live in four tables and each already has its own report, which has to be
remembered and opened separately. The tests pin that the horizon really is a horizon, that a
date-only expiry lasts until the end of its day, and that an obligation which has already
gone wrong is listed rather than filtered away.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.reports import deadlines
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestStatusOf:
    def test_a_passed_day_is_overdue(self) -> None:
        assert deadlines.status_of(-1, closing_days=30) == deadlines.OVERDUE

    def test_the_day_itself_is_due(self) -> None:
        assert deadlines.status_of(0, closing_days=30) == deadlines.DUE_SOON

    def test_inside_the_window_is_due(self) -> None:
        assert deadlines.status_of(30, closing_days=30) == deadlines.DUE_SOON

    def test_beyond_the_window_is_later(self) -> None:
        assert deadlines.status_of(31, closing_days=30) == deadlines.LATER


class TestEndOfDay:
    def test_a_date_expiry_lasts_to_the_last_second(self) -> None:
        assert deadlines._end_of_day(date(2026, 3, 31)) == datetime(2026, 3, 31, 23, 59, 59, tzinfo=UTC)


class TestCommand:
    def test_the_seeded_licence_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "deadlines", "--days", "3650"))
        kinds = {row["kind"] for row in payload["rows"]}
        assert "licence" in kinds
        assert payload["horizon_days"] == 3650

    def test_a_short_horizon_drops_the_far_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "deadlines", "--days", "0"))
        assert payload["kinds"]["licence"] == 0

    def test_the_rows_are_sorted_by_the_date_they_are_due(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "deadlines", "--days", "3650"))
        due = [row["due_at"] for row in payload["rows"]]
        assert due == sorted(due)

    def test_a_bond_inside_the_horizon_appears(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli(
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BND-9",
            "--kind",
            "surety",
            "--limit",
            "50000",
            "--valid-until",
            "2026-03-20T00:00:00Z",
        )
        assert added.code == 0, added.text
        payload = _json(cli("report", "deadlines", "--days", "3650"))
        assert payload["kinds"]["bond"] == 1

    def test_nothing_due_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "deadlines", "--days", "0"))
        assert payload["rows"] == []
        assert payload["overdue"] == 0

    def test_a_negative_horizon_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "deadlines", "--days", "-1").code == 2
