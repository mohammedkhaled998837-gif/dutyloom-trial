"""Charged, collected and outstanding, month by month."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestDutyTrend:
    def test_a_quiet_year_reads_zero(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "duty-by-month", "--month", "2026-06", "--months", "3"))
        assert payload["months"] == 3
        assert payload["total_assessed"] == "$0.00"
        assert all(row["assessed"] == "$0.00" for row in payload["rows"])

    def test_the_months_run_oldest_to_newest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-month", "--month", "2026-06", "--months", "3"))
        rows = payload["rows"]
        assert [row["month"] for row in rows] == ["2026-04", "2026-05", "2026-06"]

    def test_this_months_charge_lands_in_the_last_row(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        from dutyloom.clock import SystemClock

        today = SystemClock().now().date()
        month = f"{today.year:04d}-{today.month:02d}"
        payload = _json(cli("report", "duty-by-month", "--month", month, "--months", "2"))
        rows = payload["rows"]
        assert rows[-1]["assessed"] == lodged["total"]
        assert payload["total_assessed"] == lodged["total"]

    def test_a_collection_in_the_month_shows_as_collected(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        from dutyloom.clock import SystemClock

        today = SystemClock().now().date()
        month = f"{today.year:04d}-{today.month:02d}"
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100.00",
            "--method",
            "transfer",
            "--received-at",
            f"{month}-05T10:00:00+00:00",
        )
        payload = _json(cli("report", "duty-by-month", "--month", month, "--months", "1"))
        rows = payload["rows"]
        assert rows[0]["collected"] == "$100.00"
        assert payload["total_collected"] == "$100.00"

    def test_a_month_that_does_not_parse_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "duty-by-month", "--month", "2026-13").code == 2

    def test_zero_months_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "duty-by-month", "--months", "0").code == 2
