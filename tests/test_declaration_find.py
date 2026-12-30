"""Finding the declaration somebody is ringing about.

The number is the obvious key, and it is the one that is missing when the question is "the
laptops from SHP-1", so the search reads everything written on the paper.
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


def _line(cli: Callable[..., CliResult], description: str = "Laptops", licence: str | None = None) -> None:
    extra = ["--licence", licence] if licence else []
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-1",
            "--heading",
            "8471.30",
            "--description",
            description,
            "--quantity",
            "10",
            "--unit-price",
            "900",
            "--origin",
            "DE",
            *extra,
        ).code
        == 0
    )


class TestFind:
    def test_a_number_finds_its_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "find", "DECL-1"))
        assert payload["found"] == 1
        assert payload["rows"][0]["matched"] == ["number"]

    def test_a_line_description_finds_the_declaration_carrying_it(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli, "Laptops")
        payload = _json(cli("declaration", "find", "laptops"))
        assert payload["found"] == 1
        assert "line" in payload["rows"][0]["matched"]

    def test_a_shipment_reference_finds_its_declarations(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "find", "SHP-1"))
        assert payload["found"] == 1
        assert "shipment" in payload["rows"][0]["matched"]

    def test_a_licence_reference_finds_the_line_using_it(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli, "Laptops", licence="LIC-9")
        payload = _json(cli("declaration", "find", "LIC-9"))
        assert payload["found"] == 1
        assert "licence" in payload["rows"][0]["matched"]

    def test_a_trader_code_finds_their_declarations(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _draft(cli, "DECL-2")
        payload = _json(cli("declaration", "find", "ACME"))
        assert payload["found"] == 2

    def test_nothing_matching_is_an_empty_answer(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "find", "nothing-like-this"))
        assert payload["found"] == 0
        assert payload["rows"] == []


class TestRefusals:
    def test_an_empty_search_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("declaration", "find", "   ").code != 0

    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "find", "DECL", "--limit", "0").code != 0
