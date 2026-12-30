"""Removing a draft that was opened by mistake.

A draft that was never lodged is not history: nothing reached the authority and
nothing is owed. Anything that did is voided, which keeps the paper.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-9") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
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


class TestDiscard:
    def test_the_draft_leaves_the_list(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert (
            cli("declaration", "discard", "--declaration", "DECL-9", "--reason", "wrong shipment").code == 0
        )
        numbers = [row["number"] for row in _json(cli("declaration", "list"))["rows"]]
        assert "DECL-9" not in numbers

    def test_the_line_count_comes_back(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        payload = _json(
            cli("declaration", "discard", "--declaration", "DECL-9", "--reason", "wrong shipment")
        )
        assert payload["lines"] == 1
        assert payload["declaration"] == "DECL-9"

    def test_the_number_can_be_used_again(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert (
            cli("declaration", "discard", "--declaration", "DECL-9", "--reason", "wrong shipment").code == 0
        )
        _draft(cli, "DECL-9")

    def test_the_discard_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert (
            cli("declaration", "discard", "--declaration", "DECL-9", "--reason", "wrong shipment").code == 0
        )
        payload = _json(cli("audit", "list", "--entity", "declaration"))
        assert any(row["action"] == "discard" for row in payload["rows"])


class TestRefusals:
    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert cli("declaration", "discard", "--declaration", "DECL-9", "--reason", " ").code != 0

    def test_a_lodged_declaration_is_not_discarded(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli("declaration", "discard", "--declaration", "DECL-1", "--reason", "wrong shipment").code != 0
        )
        assert _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"]

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "discard", "--declaration", "NOPE", "--reason", "x").code != 0
