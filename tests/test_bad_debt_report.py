"""The abandonment trend, month by month."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dutyloom.clock import SystemClock
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _month() -> str:
    today = SystemClock().now().date()
    return f"{today.year:04d}-{today.month:02d}"


def _write_off(cli: Callable[..., CliResult], amount: str) -> None:
    assert (
        cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            amount,
            "--reason",
            "customer gone",
        ).code
        == 0
    )


class TestBadDebtTrend:
    def test_a_quiet_ledger_reads_zero_every_month(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "bad-debt", "--months", "3"))
        assert payload["months"] == 3
        assert payload["total_written_off"] == "$0.00"
        assert all(row["written_off"] == "$0.00" for row in payload["rows"])

    def test_the_trend_ends_with_the_month_asked_for(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "bad-debt", "--month", "2026-06", "--months", "2"))
        rows = payload["rows"]
        assert [row["month"] for row in rows] == ["2026-05", "2026-06"]

    def test_this_months_abandonment_lands_in_the_last_row(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        payload = _json(cli("report", "bad-debt", "--month", _month(), "--months", "3"))
        rows = payload["rows"]
        assert rows[-1]["written_off"] == "$100.00"
        assert payload["total_written_off"] == "$100.00"

    def test_a_recovery_shows_in_the_month_it_came_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _write_off(cli, "100.00")
        cli(
            "declaration",
            "recover",
            "--declaration",
            "DECL-1",
            "--amount",
            "40.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-28T10:00:00+00:00",
        )
        payload = _json(cli("report", "bad-debt", "--month", _month(), "--months", "1"))
        assert payload["total_recovered"] == "$40.00"

    def test_a_month_that_does_not_parse_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "bad-debt", "--month", "2026-13").code == 2

    def test_zero_months_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("report", "bad-debt", "--months", "0").code == 2
