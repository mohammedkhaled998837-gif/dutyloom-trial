"""Changing a line before the declaration is lodged.

A quantity read off the invoice wrong, a price in another currency, an origin typed
from the packing list. The answer is not to delete the line and type it again: the
re-typed line lands at the end of the list and its references have to be set again.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult]) -> None:
    created = cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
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
        "10",
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


def _line_id(cli: Callable[..., CliResult]) -> str:
    payload = _json(cli("declaration", "show", "--declaration", "DECL-1"))
    return str(payload["rows"][0]["lines"][0]["id"])


def _edit(cli: Callable[..., CliResult], line_id: str, *args: str) -> CliResult:
    return cli("declaration", "edit-line", "--declaration", "DECL-1", "--line", line_id, *args)


class TestEditLine:
    def test_the_quantity_changes(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        edited = _json(_edit(cli, _line_id(cli), "--quantity", "12"))
        assert edited["quantity"] == "12"

    def test_the_price_changes(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        edited = _json(_edit(cli, _line_id(cli), "--unit-price", "950"))
        assert edited["unit_price"] == "950.00"

    def test_the_origin_changes(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        edited = _json(_edit(cli, _line_id(cli), "--origin", "FR"))
        assert edited["origin_country"] == "FR"

    def test_the_description_changes(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        edited = _json(_edit(cli, _line_id(cli), "--description", "Laptop computers"))
        assert edited["description"] == "Laptop computers"

    def test_the_other_facts_stay(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        edited = _json(_edit(cli, _line_id(cli), "--quantity", "12"))
        assert edited["unit_price"] == "900.00"
        assert edited["origin_country"] == "DE"
        assert edited["description"] == "Laptops"

    def test_the_line_keeps_its_place(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        line_id = _line_id(cli)
        assert _edit(cli, line_id, "--quantity", "12").code == 0
        payload = _json(cli("declaration", "show", "--declaration", "DECL-1"))
        lines = payload["rows"][0]["lines"]
        assert len(lines) == 1
        assert lines[0]["line_no"] == 1

    def test_the_change_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _edit(cli, _line_id(cli), "--quantity", "12").code == 0
        payload = _json(cli("audit", "list", "--entity", "declaration_line"))
        assert any(row["action"] == "update" for row in payload["rows"])

    def test_an_edited_draft_still_lodges(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _edit(cli, _line_id(cli), "--quantity", "12").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0


class TestRefusals:
    def test_nothing_to_change_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _edit(cli, _line_id(cli)).code != 0

    def test_a_zero_quantity_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert _edit(cli, _line_id(cli), "--quantity", "0").code != 0

    def test_a_negative_price_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert _edit(cli, _line_id(cli), "--unit-price", "-5").code != 0

    def test_a_lodged_line_cannot_be_edited(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line_id(cli)
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        assert _edit(cli, line_id, "--quantity", "12").code != 0

    def test_a_line_of_another_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        created = cli(
            "declaration", "create", "--number", "DECL-2", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        assert (
            cli(
                "declaration",
                "edit-line",
                "--declaration",
                "DECL-2",
                "--line",
                _line_id(cli),
                "--quantity",
                "5",
            ).code
            != 0
        )
