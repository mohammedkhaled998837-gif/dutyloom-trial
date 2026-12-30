"""Correcting costs on a draft declaration before the duty is assessed."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest

from tests.conftest import CliResult


def _draft(cli: Callable[..., CliResult], *, number: str, freight: str = "100") -> None:
    created = cli(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        freight,
        "--insurance",
        "20",
    )
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


def _amount(text: str) -> Decimal:
    """Read a formatted amount back as a decimal, whatever the separators."""
    return Decimal(text.replace("$", "").replace(",", "").strip())


def _assessed_total(cli: Callable[..., CliResult], number: str) -> str:
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text
    assert cli("declaration", "assess", "--declaration", number).code == 0
    assert lodged.payload is not None
    return str(lodged.payload["totals"]["total"])


class TestSetCosts:
    def test_freight_change_reaches_the_assessed_duty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, number="DECL-A")
        baseline = _assessed_total(cli, "DECL-A")

        _draft(cli, number="DECL-B")
        changed = cli("declaration", "set-costs", "--declaration", "DECL-B", "--freight", "400")
        assert changed.code == 0, changed.text
        corrected = _assessed_total(cli, "DECL-B")

        assert corrected != baseline
        assert _amount(corrected) > _amount(baseline)

    def test_untouched_costs_survive(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, number="DECL-C")
        result = cli("declaration", "set-costs", "--declaration", "DECL-C", "--freight", "250")
        assert result.code == 0, result.text
        row = result.first()
        assert row["freight"].endswith("250.00")
        assert row["insurance"].endswith("20.00")

    def test_fx_override_is_recorded(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, number="DECL-D")
        result = cli("declaration", "set-costs", "--declaration", "DECL-D", "--fx-rate", "1.250000")
        assert result.code == 0, result.text
        assert result.first()["fx_rate"] == "1.250000"

    def test_a_lodged_declaration_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("declaration", "set-costs", "--declaration", "DECL-1", "--freight", "5")
        assert result.code == 2

    @pytest.mark.parametrize("rate", ["0", "-1.5", "1.2345678", "abc"])
    def test_a_bad_rate_is_rejected(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], rate: str
    ) -> None:
        _draft(cli, number="DECL-E")
        result = cli("declaration", "set-costs", "--declaration", "DECL-E", "--fx-rate", rate)
        assert result.code == 2
