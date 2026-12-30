"""``declaration duplicate``: the same goods, a new shipment."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _second_shipment(cli: Callable[..., CliResult]) -> None:
    added = cli(
        "shipment",
        "add",
        "--reference",
        "SHP-2",
        "--trader",
        "ACME",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-04-01T09:00:00Z",
    )
    assert added.code == 0, added.text


class TestDuplicate:
    def test_the_lines_come_across(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _second_shipment(cli)
        created = _json(
            cli(
                "declaration",
                "duplicate",
                "--declaration",
                "DECL-1",
                "--number",
                "DECL-2",
                "--shipment",
                "SHP-2",
            )
        )
        assert created["number"] == "DECL-2"
        assert created["state"] == "draft"
        assert created["currency"] == "EUR"
        copied = _json(cli("declaration", "show", "--declaration", "DECL-2"))["rows"][0]
        assert len(copied["lines"]) == 2

    def test_the_copy_is_its_own_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _second_shipment(cli)
        assert (
            cli(
                "declaration",
                "duplicate",
                "--declaration",
                "DECL-1",
                "--number",
                "DECL-2",
                "--shipment",
                "SHP-2",
            ).code
            == 0
        )
        shown = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert shown["number"] == "DECL-1"
        copy = _json(cli("declaration", "show", "--declaration", "DECL-2"))["rows"][0]
        assert copy["number"] == "DECL-2"
        assert len(copy["lines"]) == 2

    def test_the_costs_come_across(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _second_shipment(cli)
        created = _json(
            cli(
                "declaration",
                "duplicate",
                "--declaration",
                "DECL-1",
                "--number",
                "DECL-2",
                "--shipment",
                "SHP-2",
            )
        )
        source = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert created["freight"] == source["freight"]
        assert created["insurance"] == source["insurance"]

    def test_the_copy_is_not_assessed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _second_shipment(cli)
        created = _json(
            cli(
                "declaration",
                "duplicate",
                "--declaration",
                "DECL-1",
                "--number",
                "DECL-2",
                "--shipment",
                "SHP-2",
            )
        )
        assert created["lodged_at"] is None
        assert created["state"] == "draft"

    def test_a_duplicate_number_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _second_shipment(cli)
        result = cli(
            "declaration",
            "duplicate",
            "--declaration",
            "DECL-1",
            "--number",
            "DECL-1",
            "--shipment",
            "SHP-2",
        )
        assert result.code != 0

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "declaration",
            "duplicate",
            "--declaration",
            "DECL-1",
            "--number",
            "DECL-2",
            "--shipment",
            "SHP-NOPE",
        )
        assert result.code != 0

    def test_a_declaration_with_no_lines_cannot_be_copied(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration",
            "create",
            "--number",
            "DECL-E",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
        )
        assert created.code == 0, created.text
        result = cli(
            "declaration",
            "duplicate",
            "--declaration",
            "DECL-E",
            "--number",
            "DECL-F",
            "--shipment",
            "SHP-1",
        )
        assert result.code != 0
