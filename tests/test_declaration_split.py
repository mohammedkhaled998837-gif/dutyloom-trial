"""``declaration split``: one arrival, two declarations."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _line_ids(cli: Callable[..., CliResult], number: str) -> list[str]:
    shown = _json(cli("declaration", "show", "--declaration", number))["rows"][0]
    return [str(line["id"]) for line in shown["lines"]]


def _draft(cli: Callable[..., CliResult], number: str = "DECL-D", lines: int = 2) -> list[str]:
    """A draft declaration on SHP-1 with the lines a split needs."""
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    for index in range(lines):
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            "8471.30",
            "--description",
            f"Goods {index + 1}",
            "--quantity",
            str(index + 1),
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        assert added.code == 0, added.text
    return _line_ids(cli, number)


class TestSplit:
    def test_a_line_moves_to_the_new_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        first, second = _draft(cli)
        payload = _json(
            cli(
                "declaration",
                "split",
                "--declaration",
                "DECL-D",
                "--number",
                "DECL-SPLIT",
                "--line",
                second,
            )
        )
        assert payload["declaration"] == "DECL-D"
        assert payload["split_into"] == "DECL-SPLIT"
        assert payload["kept_lines"] == 1
        assert payload["moved_lines"] == 1
        assert payload["rows"][0]["id"] == second
        assert _line_ids(cli, "DECL-D") == [first]

    def test_the_moved_line_keeps_its_numbers(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _first, second = _draft(cli)
        before = _json(cli("declaration", "show", "--declaration", "DECL-D"))["rows"][0]["lines"][1]
        moved = _json(
            cli(
                "declaration",
                "split",
                "--declaration",
                "DECL-D",
                "--number",
                "DECL-SPLIT",
                "--line",
                second,
            )
        )["rows"][0]
        assert moved["heading_id"] == before["heading_id"]
        assert moved["quantity"] == before["quantity"]
        assert moved["unit_price"] == before["unit_price"]
        assert moved["origin_country"] == before["origin_country"]

    def test_the_new_declaration_is_on_the_same_shipment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _first, second = _draft(cli)
        payload = _json(
            cli(
                "declaration",
                "split",
                "--declaration",
                "DECL-D",
                "--number",
                "DECL-SPLIT",
                "--line",
                second,
            )
        )
        source = _json(cli("declaration", "show", "--declaration", "DECL-D"))["rows"][0]
        split = _json(cli("declaration", "show", "--declaration", str(payload["split_into"])))["rows"][0]
        assert split["shipment_id"] == source["shipment_id"]
        assert split["currency"] == source["currency"]

    def test_several_lines_move_together(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        first, second, third = _draft(cli, lines=3)
        payload = _json(
            cli(
                "declaration",
                "split",
                "--declaration",
                "DECL-D",
                "--number",
                "DECL-SPLIT",
                "--line",
                second,
                "--line",
                third,
            )
        )
        assert payload["kept_lines"] == 1
        assert payload["moved_lines"] == 2
        assert _line_ids(cli, "DECL-D") == [first]

    def test_a_split_cannot_take_every_line(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        first, second = _draft(cli)
        result = cli(
            "declaration",
            "split",
            "--declaration",
            "DECL-D",
            "--number",
            "DECL-SPLIT",
            "--line",
            first,
            "--line",
            second,
        )
        assert result.code != 0
        assert len(_line_ids(cli, "DECL-D")) == 2

    def test_a_line_from_another_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        first, _second = _draft(cli, number="DECL-D")
        other = _draft(cli, number="DECL-OTHER")
        result = cli(
            "declaration",
            "split",
            "--declaration",
            "DECL-OTHER",
            "--number",
            "DECL-SPLIT",
            "--line",
            first,
        )
        assert result.code != 0
        assert len(_line_ids(cli, "DECL-OTHER")) == len(other)

    def test_a_lodged_declaration_cannot_be_split(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        second = _line_ids(cli, "DECL-1")[1]
        result = cli(
            "declaration",
            "split",
            "--declaration",
            "DECL-1",
            "--number",
            "DECL-SPLIT",
            "--line",
            second,
        )
        assert result.code != 0

    def test_a_duplicate_number_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("declaration", "create", "--number", "DECL-D", "--shipment", "SHP-1", "--currency", "EUR")
        for heading, price in (("8471.30", "100"), ("2202.10", "5")):
            added = cli(
                "declaration",
                "add-line",
                "--declaration",
                "DECL-D",
                "--heading",
                heading,
                "--description",
                "Goods",
                "--quantity",
                "1",
                "--unit-price",
                price,
                "--origin",
                "DE",
            )
            assert added.code == 0, added.text
        lines = _line_ids(cli, "DECL-D")
        result = cli(
            "declaration",
            "split",
            "--declaration",
            "DECL-D",
            "--number",
            "DECL-D",
            "--line",
            lines[1],
        )
        assert result.code != 0
