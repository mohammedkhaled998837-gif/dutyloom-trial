"""The per-shipment cost report: charges, declared costs and the effective rate."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.reports.shipment_cost import to_usd
from tests.conftest import CliResult


class TestCurrencyConversion:
    def test_a_rate_converts_a_foreign_cost(self) -> None:
        assert to_usd(Money(10000), 1_100_000).cents == 11000

    def test_rounding_is_half_up(self) -> None:
        assert to_usd(Money(1), 1_500_000).cents == 2

    def test_a_parity_rate_leaves_the_amount_alone(self) -> None:
        assert to_usd(Money(4321), 1_000_000).cents == 4321

    def test_a_missing_rate_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            to_usd(Money(100), 0)
        assert caught.value.code is ErrorCode.INVALID_RATE


class TestReport:
    def test_the_report_adds_charges_and_declared_costs(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "shipment-cost", "--reference", "SHP-1")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["shipment"] == "SHP-1"
        assert result.payload["declarations"] == 1
        assert result.payload["charges"] != "$0.00"

    def test_the_declared_costs_are_converted_to_usd(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "shipment-cost", "--reference", "SHP-1")
        assert result.payload is not None
        row = result.payload["rows"][0]
        assert row["freight_usd"] == "$110.00"
        assert row["insurance_usd"] == "$22.00"
        assert row["declared_costs_usd"] == "$132.00"

    def test_the_landed_cost_covers_both_sides(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "shipment-cost", "--reference", "SHP-1")
        assert result.payload is not None
        charges = _amount(result.payload["charges"])
        costs = _amount(result.payload["declared_costs_usd"])
        assert _amount(result.payload["landed_cost"]) == _amount(result.payload["assessed_total"]) + costs
        # The duty charged and the assessed total are the same figure: the value of
        # the goods is not a charge, so it cannot be larger than one.
        assert charges == _amount(result.payload["assessed_total"])

    def test_the_effective_rate_is_in_basis_points(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("report", "shipment-cost", "--reference", "SHP-1")
        assert result.payload is not None
        rate = int(result.payload["effective_rate_bp"])
        assert 0 < rate < 10_000

    def test_a_draft_shipment_reports_zero_charges(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-D",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "50",
            "--insurance",
            "10",
        )
        result = cli("report", "shipment-cost", "--reference", "SHP-1")
        assert result.payload is not None
        assert result.payload["charges"] == "$0.00"
        assert result.payload["declared_costs_usd"] == "$66.00"

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "shipment-cost", "--reference", "NOPE").code == 2


def _amount(text: str) -> Decimal:
    return Decimal(text.replace("$", "").replace(",", ""))
