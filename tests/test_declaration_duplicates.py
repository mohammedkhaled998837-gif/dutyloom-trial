"""The same goods declared twice.

The most expensive mistake in a customs file is a charge paid twice, and it does
not announce itself: the ledger simply owes more than the goods are worth.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _declare(cli: Callable[..., CliResult], number: str, shipment: str = "SHP-1") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", shipment, "--currency", "EUR")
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
    assert cli("declaration", "lodge", "--declaration", number).code == 0


class TestDuplicates:
    def test_a_single_declaration_is_not_a_duplicate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        payload = _json(cli("declaration", "duplicates"))
        assert payload["groups"] == 0

    def test_the_same_goods_twice_is_caught(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        _declare(cli, "DECL-2")
        payload = _json(cli("declaration", "duplicates"))
        assert payload["groups"] == 1
        row = payload["rows"][0]
        assert row["shipment"] == "SHP-1"
        assert row["declarations"] == 2
        assert sorted(row["numbers"]) == ["DECL-1", "DECL-2"]

    def test_a_different_total_is_not_a_duplicate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        created = cli(
            "declaration", "create", "--number", "DECL-2", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-2",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "4",
            "--unit-price",
            "900",
            "--origin",
            "DE",
        )
        assert added.code == 0, added.text
        assert cli("declaration", "lodge", "--declaration", "DECL-2").code == 0
        assert _json(cli("declaration", "duplicates"))["groups"] == 0

    def test_a_voided_copy_is_not_a_duplicate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        _declare(cli, "DECL-2")
        assert cli("declaration", "void", "--declaration", "DECL-2", "--reason", "lodged twice").code == 0
        assert _json(cli("declaration", "duplicates"))["groups"] == 0

    def test_two_shipments_are_not_duplicates(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli(
            "shipment",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "SHP-2",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-04-01T09:00:00Z",
        )
        assert added.code == 0, added.text
        _declare(cli, "DECL-1", "SHP-1")
        _declare(cli, "DECL-2", "SHP-2")
        assert _json(cli("declaration", "duplicates"))["groups"] == 0
