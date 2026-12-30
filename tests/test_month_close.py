"""Closing one month: assessed, collected, returned and still owed."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

import pytest

from dutyloom.clock import UTC
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.reports.month_close import MonthWindow
from tests.conftest import CliResult


def _this_month() -> str:
    """The month the CLI's own clock is in, so the fixtures land inside it."""
    return datetime.now(tz=UTC).strftime("%Y-%m")


class TestMonthWindow:
    def test_a_month_is_parsed_from_its_label(self) -> None:
        window = MonthWindow.parse("2026-03")
        assert window.starts_at.isoformat().startswith("2026-03-01")
        assert window.ends_at.isoformat().startswith("2026-04-01")

    def test_december_rolls_into_the_next_year(self) -> None:
        window = MonthWindow.parse("2026-12")
        assert window.ends_at.isoformat().startswith("2027-01-01")

    @pytest.mark.parametrize("text", ["2026-13", "2026-00", "March", "2026-3-1", ""])
    def test_a_malformed_month_is_refused(self, text: str) -> None:
        with pytest.raises(DutyloomError) as caught:
            MonthWindow.parse(text)
        assert caught.value.code is ErrorCode.INVALID_PERIOD


class TestReport:
    def test_an_assessed_month_reports_its_duty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "month-close", "--month", _this_month())
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["assessed"]["count"] >= 1
        assert result.payload["assessed"]["total"] != "$0.00"

    def test_a_payment_is_counted_as_collection(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "transfer",
            "--received-at",
            f"{_this_month()}-01T00:00:00Z",
        )
        result = cli("report", "month-close", "--month", _this_month())
        assert result.payload is not None
        assert result.payload["collected"]["count"] == 1
        assert result.payload["outstanding"]["total"] == "$0.00"

    def test_receipt_and_return_are_separate_movements(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        recorded = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "cheque",
            "--received-at",
            f"{_this_month()}-01T00:00:00Z",
        )
        assert recorded.payload is not None
        payment_id = recorded.payload["payment"]["id"]
        cli("payment", "reverse", "--payment", payment_id, "--reason", "bounced")
        result = cli("report", "month-close", "--month", _this_month())
        assert result.payload is not None
        assert result.payload["collected"]["count"] == 1
        assert result.payload["collected"]["total"] == result.payload["reversed"]["total"]
        assert result.payload["reversed"]["count"] == 1
        assert result.payload["outstanding"]["total"] != "$0.00"

    def test_another_month_is_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = cli("report", "month-close", "--month", "2020-01")
        assert result.payload is not None
        assert result.payload["assessed"]["count"] == 0

    def test_the_window_is_stated_in_the_answer(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "month-close", "--month", _this_month())
        assert result.payload is not None
        assert result.payload["month"] == _this_month()
        assert result.payload["starts_at"].endswith("Z")

    def test_a_bad_month_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "month-close", "--month", "2026-99").code == 2

    def test_one_trader_can_be_closed_alone(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("trader", "add", "--code", "OTHER", "--name", "Other Ltd")
        result = cli("report", "month-close", "--month", _this_month(), "--trader", "OTHER")
        assert result.payload is not None
        assert result.payload["assessed"]["count"] == 0
