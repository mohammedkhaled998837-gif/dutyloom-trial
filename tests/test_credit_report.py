"""Money held on account, and how long it has been there."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str, received_at: str = "2026-12-01T10:00:00+00:00") -> None:
    assert (
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            amount,
            "--method",
            "transfer",
            "--received-at",
            received_at,
            "--no-allocate",
        ).code
        == 0
    )


class TestCreditReport:
    def test_nothing_held_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "credit"))
        assert payload["rows"] == []
        assert payload["total_credit"] == "$0.00"

    def test_a_payment_nothing_claimed_shows_as_credit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "75.00")
        payload = _json(cli("report", "credit"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["credit"] == "$75.00"
        assert row["payments"] == 1
        assert payload["total_credit"] == "$75.00"

    def test_the_oldest_held_money_comes_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "OTHER", "--name", "Other Imports").code == 0
        _pay(cli, "10.00", received_at="2026-01-05T10:00:00+00:00")
        cli(
            "payment",
            "record",
            "--trader",
            "OTHER",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-20T10:00:00+00:00",
            "--no-allocate",
        )
        rows = _json(cli("report", "credit"))["rows"]
        assert rows[0]["trader"] == "ACME"
        assert rows[0]["oldest_days"] > rows[1]["oldest_days"]

    def test_an_allocated_payment_is_not_credit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-01T10:00:00+00:00",
        )
        assert _json(cli("report", "credit"))["rows"] == []

    def test_one_trader_can_be_read_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "75.00")
        payload = _json(cli("report", "credit", "--trader", "ACME"))
        assert payload["traders"] == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "credit", "--trader", "NOPE").code == 2


class TestCreditAgeing:
    def test_money_held_lands_in_its_bucket(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "40.00", received_at="2026-12-20T10:00:00+00:00")
        payload = _json(cli("report", "credit"))
        row = payload["rows"][0]
        assert row["bucket"] == "0-30"
        assert payload["buckets"]["0-30"] == "$40.00"
        assert payload["buckets"]["180+"] == "$0.00"

    def test_old_money_lands_in_the_last_bucket(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "40.00", received_at="2025-01-05T10:00:00+00:00")
        payload = _json(cli("report", "credit"))
        assert payload["rows"][0]["bucket"] == "180+"
        assert payload["buckets"]["180+"] == "$40.00"

    def test_min_days_hides_what_is_newer(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "40.00", received_at="2026-12-20T10:00:00+00:00")
        payload = _json(cli("report", "credit", "--min-days", "90"))
        assert payload["rows"] == []
        assert payload["total_credit"] == "$0.00"
