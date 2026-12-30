"""Splitting a line's quantity across two lines of one declaration.

One invoice line often covers two treatments of the same goods, and the authority wants
each declared separately. Splitting by quantity keeps the total where the invoice put it.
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
    )
    assert added.code == 0, added.text
    payload = _json(cli("declaration", "show", "--declaration", "DECL-1"))
    return str(payload["rows"][0]["lines"][-1]["id"])


class TestSplitLine:
    def test_the_declaration_gains_a_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        assert (
            cli(
                "declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "4"
            ).code
            == 0
        )
        assert _json(cli("declaration", "lines", "DECL-1"))["lines"] == 2

    def test_the_two_parts_add_up_to_the_line_it_came_from(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        payload = _json(
            cli("declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "4")
        )
        assert payload["quantity"] == "6"
        assert payload["new_quantity"] == "4"

    def test_the_new_line_keeps_the_heading_price_and_origin(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        _json(
            cli(
                "declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "2.5"
            )
        )
        rows = _json(cli("declaration", "lines", "DECL-1"))["rows"]
        assert [row["quantity"] for row in rows] == ["7.5", "2.5"]
        assert all(row["unit_price"] == "EUR 900.00" for row in rows)
        assert all(row["origin"] == "DE" for row in rows)

    def test_the_new_line_keeps_the_licence_reference(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli)
        assert (
            cli(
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
                "--licence",
                "LIC-9",
            ).code
            == 0
        )
        rows = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
        restricted = str(rows[-1]["id"])
        _json(
            cli(
                "declaration",
                "split-line",
                "--declaration",
                "DECL-1",
                "--line",
                restricted,
                "--quantity",
                "5",
            )
        )
        after = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]["lines"]
        assert [row["licence_ref"] for row in after] == [None, "LIC-9", "LIC-9"]

    def test_the_value_of_the_declaration_does_not_move(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        before = _json(cli("declaration", "valuation", "DECL-1"))
        _json(
            cli("declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "3")
        )
        after = _json(cli("declaration", "valuation", "DECL-1"))
        assert after["goods_total_usd"] == before["goods_total_usd"]
        assert after["customs_value_usd"] == before["customs_value_usd"]

    def test_the_split_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        _json(
            cli("declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "1")
        )
        rows = _json(cli("audit", "list", "--entity", "declaration_line"))["rows"]
        assert any(row["action"] == "split" for row in rows)


class TestRefusals:
    def test_a_lodged_declaration_does_not_split(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "show", "--declaration", "DECL-1"))
        line_id = str(payload["rows"][0]["lines"][0]["id"])
        assert (
            cli(
                "declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "1"
            ).code
            != 0
        )

    def test_a_zero_split_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        line_id = _line(cli)
        assert (
            cli(
                "declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "0"
            ).code
            != 0
        )

    def test_taking_the_whole_line_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        assert (
            cli(
                "declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "10"
            ).code
            != 0
        )

    def test_more_than_the_line_holds_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        line_id = _line(cli)
        assert (
            cli(
                "declaration", "split-line", "--declaration", "DECL-1", "--line", line_id, "--quantity", "11"
            ).code
            != 0
        )

    def test_a_line_from_another_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _draft(cli, "DECL-2")
        line_id = _line(cli)
        assert (
            cli(
                "declaration", "split-line", "--declaration", "DECL-2", "--line", line_id, "--quantity", "1"
            ).code
            != 0
        )
