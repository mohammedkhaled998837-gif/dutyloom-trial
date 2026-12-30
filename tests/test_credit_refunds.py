"""Giving back money the broker was holding, and the rules around it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _hold(cli: Callable[..., CliResult], amount: str) -> None:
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
            "2026-12-01T10:00:00+00:00",
            "--no-allocate",
        ).code
        == 0
    )


def _refund(cli: Callable[..., CliResult], amount: str, reason: str = "returned to the client") -> CliResult:
    return cli(
        "payment",
        "credit-refund",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--reason",
        reason,
        "--received-at",
        "2026-12-28T10:00:00+00:00",
        "--reference",
        "BANK-OUT-1",
    )


class TestCreditRefund:
    def test_held_money_can_be_given_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "75.00")
        result = _refund(cli, "75.00")
        assert result.code == 0, result.text
        assert result.first()["amount"] == "$75.00"
        assert _json(cli("report", "credit"))["total_credit"] == "$0.00"

    def test_giving_back_more_than_is_held_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "10.00")
        assert _refund(cli, "75.00").code == 2

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _hold(cli, "10.00")
        assert _refund(cli, "10.00", reason="  ").code == 2

    def test_the_statement_shows_it_as_its_own_kind(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "40.00")
        assert _refund(cli, "40.00").code == 0
        rows = _json(cli("report", "statement", "--trader", "ACME"))["rows"]
        kinds = [row["kind"] for row in rows]
        assert "credit_refund" in kinds
        assert "refund" not in kinds

    def test_the_month_cash_counts_it_as_money_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "40.00")
        assert _refund(cli, "40.00").code == 0
        month = _month()
        payload = _json(cli("report", "cash", "--month", month))
        assert payload["credit_refunded"]["total"] == "$40.00"
        assert payload["credit_refunded"]["count"] == 1

    def test_the_identities_still_hold(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _hold(cli, "40.00")
        assert _refund(cli, "40.00").code == 0
        report = _json(cli("data", "invariants"))
        assert report["holds"] is True, report
        assert "credit_refund_within_what_is_held" in report["checks"]


def _month() -> str:
    from dutyloom.clock import SystemClock

    today = SystemClock().now().date()
    return f"{today.year:04d}-{today.month:02d}"
