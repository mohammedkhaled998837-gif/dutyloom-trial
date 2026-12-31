"""Licences by how long they have left, because an expired one stops the goods."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from dutyloom.reports import licences
from tests.conftest import CliResult
from tests.desk_day import desk_now


def _soon() -> str:
    """A day that is still ahead of the desk, whenever the suite happens to run.

    The report reads the wall clock, so a hard-coded date turns the test red the day after it was
    written: a licence that was expiring yesterday is expired today.
    """
    return desk_now().date().isoformat()


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _add(cli: Callable[..., CliResult], reference: str, valid_to: str) -> None:
    added = cli(
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH-2",
        "--reference",
        reference,
        "--from",
        "2026-01-01",
        "--to",
        valid_to,
    )
    assert added.code == 0, added.text


class TestStatusOf:
    def test_a_past_last_day_is_expired(self) -> None:
        assert licences.status_of(-1) == licences.EXPIRED

    def test_the_last_day_itself_is_expiring(self) -> None:
        assert licences.status_of(0) == licences.EXPIRING

    def test_the_warning_window_is_expiring(self) -> None:
        assert licences.status_of(30) == licences.EXPIRING

    def test_beyond_the_window_is_active(self) -> None:
        assert licences.status_of(31) == licences.ACTIVE

    def test_the_window_can_be_narrowed(self) -> None:
        assert licences.status_of(5, expiring_days=3) == licences.ACTIVE


class TestLicencesCommand:
    def test_the_seeded_licence_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "licences"))
        assert payload["count"] == 1
        row = payload["licences"][0]
        assert row["reference"] == "LIC-9"
        assert row["authority"] == "FOOD-AUTH"
        assert row["trader"] == "ACME"
        assert row["heading"] == "2202.10"
        expected = (datetime(2026, 12, 31, tzinfo=UTC).date() - desk_now().date()).days
        assert row["days_left"] == expected
        assert payload["active"] + payload["expiring"] + payload["expired"] == 1

    def test_the_soonest_expiry_comes_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _add(cli, "LIC-SOON", _soon())
        payload = _json(cli("report", "licences"))
        assert payload["count"] == 2
        assert payload["licences"][0]["reference"] == "LIC-SOON"
        assert payload["licences"][0]["days_left"] < payload["licences"][1]["days_left"]

    def test_a_far_licence_is_active(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _add(cli, "LIC-LONG", "2030-12-31")
        payload = _json(cli("report", "licences"))
        rows = {row["reference"]: row for row in payload["licences"]}
        assert rows["LIC-LONG"]["status"] == licences.ACTIVE

    def test_the_window_moves_the_status(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _add(cli, "LIC-SOON", _soon())
        narrow = _json(cli("report", "licences", "--expiring-days", "1"))
        rows = {row["reference"]: row for row in narrow["licences"]}
        assert rows["LIC-SOON"]["status"] == licences.EXPIRING
        assert rows["LIC-SOON"]["days_left"] <= 1

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "licences", "--expiring-days", "-1").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "licences", "--trader", "NOPE").code == 2
