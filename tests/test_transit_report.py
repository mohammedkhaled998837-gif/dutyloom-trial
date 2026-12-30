"""Bonded movements and the deadlines they carry."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from dutyloom.reports import transit
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult], reference: str = "BND-1") -> None:
    until = (datetime.now(tz=UTC) + timedelta(days=200)).isoformat()
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--kind",
        "surety",
        "--limit",
        "100000",
        "--valid-until",
        until,
    )
    assert added.code == 0, added.text


def _transit(cli: Callable[..., CliResult], days: int, *, declaration: str = "DECL-1") -> str:
    opened = cli(
        "bond",
        "transit-open",
        "--declaration",
        declaration,
        "--bond",
        "BND-1",
        "--destination",
        "EGALY",
        "--days",
        str(days),
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["transit"])


class TestTransitReportCommand:
    def test_no_movements_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "transit"))
        assert payload["open"] == 0
        assert payload["overdue"] == 0
        assert payload["rows"] == []

    def test_an_open_movement_shows_its_deadline(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        movement = _transit(cli, 60)
        payload = _json(cli("report", "transit"))
        row = payload["rows"][0]
        assert row["transit"] == movement
        assert row["declaration"] == "DECL-1"
        assert row["bond"] == "BND-1"
        assert row["destination"] == "EGALY"
        assert row["days_left"] in {59, 60}
        assert row["status"] == transit.OPEN

    def test_a_short_deadline_is_closing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _bond(cli)
        _transit(cli, 3)
        payload = _json(cli("report", "transit"))
        assert payload["rows"][0]["status"] == transit.CLOSING
        assert payload["closing"] == 1

    def test_a_closed_movement_leaves_the_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        movement = _transit(cli, 10)
        assert cli("bond", "transit-close", "--transit", movement).code == 0
        assert _json(cli("report", "transit"))["open"] == 0

    def test_a_narrow_window_makes_a_short_deadline_open(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli)
        _transit(cli, 5)
        payload = _json(cli("report", "transit", "--closing-days", "1"))
        assert payload["rows"][0]["status"] == transit.OPEN

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "transit", "--closing-days", "-1").code == 2


class TestTransitStatus:
    def test_a_passed_deadline_is_overdue(self) -> None:
        assert transit.status_of(-1) == transit.OVERDUE

    def test_the_deadline_day_itself_is_closing(self) -> None:
        assert transit.status_of(0) == transit.CLOSING

    def test_the_window_is_closing(self) -> None:
        assert transit.status_of(transit.CLOSING_DAYS) == transit.CLOSING

    def test_beyond_the_window_is_open(self) -> None:
        assert transit.status_of(transit.CLOSING_DAYS + 1) == transit.OPEN

    def test_the_window_can_be_narrowed(self) -> None:
        assert transit.status_of(3, closing_days=1) == transit.OPEN
