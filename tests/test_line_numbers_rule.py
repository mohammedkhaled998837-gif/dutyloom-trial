"""A line's numbers are checked once, and every path that writes a line gets the answer.

The quantity and the price were checked in the method that added a line, again in the method
that edited one, and a third time in the one that copied one. Three copies of one rule; the path
that did not get a copy would have written a line with no goods on it.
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
    cli(
        "declaration",
        "create",
        "--number",
        "DECL-L",
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        "0",
        "--insurance",
        "0",
    )


class TestTheNumbersAreOneRule:
    def test_adding_a_line_with_no_quantity_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-L",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "0",
            "--unit-price",
            "10",
            "--origin",
            "DE",
        )
        assert added.code == 2

    def test_adding_a_line_with_a_negative_price_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-L",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "1",
            "--unit-price",
            "-10",
            "--origin",
            "DE",
        )
        assert added.code == 2

    def test_editing_a_line_to_no_quantity_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = _json(
            cli(
                "declaration",
                "add-line",
                "--declaration",
                "DECL-L",
                "--heading",
                "8471.30",
                "--description",
                "Laptops",
                "--quantity",
                "2",
                "--unit-price",
                "10",
                "--origin",
                "DE",
            )
        )
        line = added["rows"][0]["id"]
        edited = cli(
            "declaration",
            "edit-line",
            "--declaration",
            "DECL-L",
            "--line",
            str(line),
            "--quantity",
            "0",
        )
        assert edited.code == 2

    def test_editing_a_line_to_a_negative_price_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = _json(
            cli(
                "declaration",
                "add-line",
                "--declaration",
                "DECL-L",
                "--heading",
                "8471.30",
                "--description",
                "Laptops",
                "--quantity",
                "2",
                "--unit-price",
                "10",
                "--origin",
                "DE",
            )
        )
        line = added["rows"][0]["id"]
        edited = cli(
            "declaration",
            "edit-line",
            "--declaration",
            "DECL-L",
            "--line",
            str(line),
            "--unit-price",
            "-1",
        )
        assert edited.code == 2

    def test_copying_a_line_with_no_quantity_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        added = _json(
            cli(
                "declaration",
                "add-line",
                "--declaration",
                "DECL-L",
                "--heading",
                "8471.30",
                "--description",
                "Laptops",
                "--quantity",
                "2",
                "--unit-price",
                "10",
                "--origin",
                "DE",
            )
        )
        line = added["rows"][0]["id"]
        copied = cli(
            "declaration",
            "duplicate-line",
            "--declaration",
            "DECL-L",
            "--line",
            str(line),
            "--quantity",
            "0",
        )
        assert copied.code == 2

    def test_a_good_line_still_lands(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        added = _json(
            cli(
                "declaration",
                "add-line",
                "--declaration",
                "DECL-L",
                "--heading",
                "8471.30",
                "--description",
                "Laptops",
                "--quantity",
                "2",
                "--unit-price",
                "10",
                "--origin",
                "DE",
            )
        )
        assert added["lines"] == 1
