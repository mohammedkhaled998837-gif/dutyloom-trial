"""Renumbering a declaration's lines before it is lodged.

The paper copy has to read in the order the invoice reads, and a line added late sits at
the bottom however early it belongs on the page.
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


def _add(cli: Callable[..., CliResult], description: str, heading: str = "8471.30") -> str:
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-1",
        "--heading",
        heading,
        "--description",
        description,
        "--quantity",
        "1",
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    lines = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
    return str(lines[-1]["id"])


def _order(cli: Callable[..., CliResult]) -> list[str]:
    lines = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
    return [str(line["description"]) for line in lines]


class TestReorderLine:
    def test_a_late_line_moves_to_the_top(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _add(cli, "Laptops")
        last = _add(cli, "Screens")
        assert (
            cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", last, "--to", "1").code
            == 0
        )
        assert _order(cli) == ["Screens", "Laptops"]

    def test_the_other_lines_keep_their_order(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _add(cli, "Laptops")
        second = _add(cli, "Screens")
        _add(cli, "Cables")
        assert (
            cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", second, "--to", "3").code
            == 0
        )
        assert _order(cli) == ["Laptops", "Cables", "Screens"]

    def test_the_line_numbers_are_one_to_n_with_no_gaps(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _add(cli, "Laptops")
        second = _add(cli, "Screens")
        _add(cli, "Cables")
        payload = _json(
            cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", second, "--to", "1")
        )
        assert [row["line_no"] for row in payload["rows"]] == [1, 2, 3]

    def test_the_value_of_the_declaration_does_not_move(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _add(cli, "Laptops")
        last = _add(cli, "Screens")
        before = _json(cli("declaration", "valuation", "DECL-1"))
        cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", last, "--to", "1")
        after = _json(cli("declaration", "valuation", "DECL-1"))
        assert after["customs_value_usd"] == before["customs_value_usd"]

    def test_the_reorder_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _add(cli, "Laptops")
        last = _add(cli, "Screens")
        cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", last, "--to", "1")
        rows = _json(cli("audit", "list", "--entity", "declaration_line"))["rows"]
        assert any(row["action"] == "reorder" for row in rows)


class TestRefusals:
    def test_a_lodged_declaration_does_not_reorder(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        lines = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
        line_id = str(lines[-1]["id"])
        assert (
            cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", line_id, "--to", "1").code
            != 0
        )

    def test_position_zero_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        first = _add(cli, "Laptops")
        assert (
            cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", first, "--to", "0").code
            != 0
        )

    def test_a_position_past_the_end_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        first = _add(cli, "Laptops")
        assert (
            cli("declaration", "reorder-line", "--declaration", "DECL-1", "--line", first, "--to", "5").code
            != 0
        )

    def test_a_line_from_another_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _draft(cli, "DECL-2")
        line_id = _add(cli, "Laptops")
        assert (
            cli("declaration", "reorder-line", "--declaration", "DECL-2", "--line", line_id, "--to", "1").code
            != 0
        )
