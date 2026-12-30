"""Copying a line onto the end of the same declaration.

The same goods often arrive in two packages, and retyping the second line is where the
licence reference is forgotten.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-1") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _line(cli: Callable[..., CliResult], quantity: str = "10") -> str:
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-1",
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        quantity,
        "--unit-price",
        "900",
        "--origin",
        "DE",
        "--licence",
        "LIC-9",
    )
    assert added.code == 0, added.text
    lines = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
    return str(lines[-1]["id"])


class TestDuplicateLine:
    def test_the_declaration_gains_a_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        assert cli("declaration", "duplicate-line", "--declaration", "DECL-1", "--line", line_id).code == 0
        assert _json(cli("declaration", "lines", "DECL-1"))["lines"] == 2

    def test_the_copy_keeps_the_price_and_the_licence(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        copied = _json(cli("declaration", "duplicate-line", "--declaration", "DECL-1", "--line", line_id))
        assert copied["unit_price"] == "900.00"
        assert copied["licence_ref"] == "LIC-9"
        assert copied["quantity"] == "10"

    def test_the_copy_takes_its_own_quantity(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        copied = _json(
            cli(
                "declaration",
                "duplicate-line",
                "--declaration",
                "DECL-1",
                "--line",
                line_id,
                "--quantity",
                "4",
            )
        )
        assert copied["quantity"] == "4"
        assert _json(cli("declaration", "lines", "DECL-1"))["rows"][0]["quantity"] == "10"

    def test_the_copy_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        cli("declaration", "duplicate-line", "--declaration", "DECL-1", "--line", line_id)
        rows = _json(cli("audit", "list", "--entity", "declaration_line"))["rows"]
        assert any(row["action"] == "duplicate" for row in rows)


class TestRefusals:
    def test_a_lodged_declaration_does_not_take_a_copy(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        lines = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
        line_id = str(lines[-1]["id"])
        assert cli("declaration", "duplicate-line", "--declaration", "DECL-1", "--line", line_id).code != 0

    def test_a_zero_quantity_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        line_id = _line(cli)
        assert (
            cli(
                "declaration",
                "duplicate-line",
                "--declaration",
                "DECL-1",
                "--line",
                line_id,
                "--quantity",
                "0",
            ).code
            != 0
        )

    def test_a_line_from_another_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _draft(cli, "DECL-2")
        line_id = _line(cli)
        assert cli("declaration", "duplicate-line", "--declaration", "DECL-2", "--line", line_id).code != 0
