"""Moving a line onto another draft declaration.

A consignment split across two declarations is entered on one of them first, and the
line that belongs on the other has to be able to follow it without being retyped.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _line(cli: Callable[..., CliResult], number: str, quantity: str = "10") -> str:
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
        quantity,
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    payload = _json(cli("declaration", "show", "--declaration", number))
    return str(payload["rows"][0]["lines"][-1]["id"])


class TestMoveLine:
    def test_the_line_leaves_the_first_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        line_id = _line(cli, "DECL-1")
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-1", "--line", line_id, "--to", "DECL-2"
            ).code
            == 0
        )
        assert _json(cli("declaration", "lines", "DECL-1"))["lines"] == 0

    def test_the_line_arrives_on_the_second(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        line_id = _line(cli, "DECL-1")
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-1", "--line", line_id, "--to", "DECL-2"
            ).code
            == 0
        )
        payload = _json(cli("declaration", "lines", "DECL-2"))
        assert payload["lines"] == 1
        assert payload["rows"][0]["quantity"] == "10"

    def test_the_line_keeps_its_facts(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        line_id = _line(cli, "DECL-1")
        moved = _json(
            cli("declaration", "move-line", "--declaration", "DECL-1", "--line", line_id, "--to", "DECL-2")
        )
        assert moved["unit_price"] == "900.00"
        assert moved["origin_country"] == "DE"

    def test_the_move_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        line_id = _line(cli, "DECL-1")
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-1", "--line", line_id, "--to", "DECL-2"
            ).code
            == 0
        )
        payload = _json(cli("audit", "list", "--entity", "declaration_line"))
        assert any(row["action"] == "move" for row in payload["rows"])


class TestRefusals:
    def test_a_lodged_declaration_does_not_take_a_line(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-2")
        line_id = _line(cli, "DECL-2")
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-2", "--line", line_id, "--to", "DECL-1"
            ).code
            != 0
        )

    def test_the_same_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        line_id = _line(cli, "DECL-1")
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-1", "--line", line_id, "--to", "DECL-1"
            ).code
            != 0
        )

    def test_another_traders_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        line_id = _line(cli, "DECL-1")
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        added = cli(
            "shipment",
            "add",
            "--trader",
            "BETA",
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
        other = cli("declaration", "create", "--number", "DECL-9", "--shipment", "SHP-2", "--currency", "EUR")
        assert other.code == 0, other.text
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-1", "--line", line_id, "--to", "DECL-9"
            ).code
            != 0
        )

    def test_an_unknown_line_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        assert (
            cli(
                "declaration", "move-line", "--declaration", "DECL-1", "--line", "line-NOPE", "--to", "DECL-2"
            ).code
            != 0
        )
