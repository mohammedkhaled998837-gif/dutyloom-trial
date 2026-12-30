"""Which declarations cleared under one licence.

A desk renewing a licence is asked what it was used for, and the answer is the
assessed lines that name it - not the lines that name it today.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _licence_id(cli: Callable[..., CliResult], reference: str = "LIC-9") -> str:
    for row in _json(cli("licence", "list"))["rows"]:
        if row["reference"] == reference:
            return str(row["id"])
    raise AssertionError(f"no licence {reference}")


def _declare(cli: Callable[..., CliResult], number: str, licence: str | None = "LIC-9") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    argv = [
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "2202.10",
        "--description",
        "Cans",
        "--quantity",
        "10",
        "--unit-price",
        "2",
        "--origin",
        "DE",
    ]
    if licence is not None:
        argv += ["--licence", licence]
    added = cli(*argv)
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0


class TestUsage:
    def test_an_unused_licence_has_no_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("licence", "usage", "--licence", _licence_id(cli)))
        assert payload["lines"] == []
        assert payload["duty_listed"] == "$0.00"
        assert payload["declarations_listed"] == 0

    def test_a_licensed_declaration_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-1")
        payload = _json(cli("licence", "usage", "--licence", _licence_id(cli)))
        assert payload["declarations_listed"] == 1
        line = payload["lines"][0]
        assert line["declaration"] == "DECL-1"
        assert line["heading"] == "2202.10"
        assert line["quantity"] == "10"

    def test_the_duty_adds_up(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _declare(cli, "DECL-1")
        _declare(cli, "DECL-2")
        payload = _json(cli("licence", "usage", "--licence", _licence_id(cli)))
        assert payload["declarations_listed"] == 2
        assert payload["duty_listed"] != "$0.00"

    def test_the_licence_itself_is_read_beside_the_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("licence", "usage", "--licence", _licence_id(cli)))
        assert payload["reference"] == "LIC-9"
        assert payload["heading"] == "2202.10"

    def test_an_unknown_licence_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("licence", "usage", "--licence", "lic-NOPE").code != 0
