"""A copied line goes through the same rule every other line goes through.

Cloning a declaration onto another trader's shipment copies its lines. The copy used to be
written straight to the store, so a licence reference that the new trader does not hold landed
on the paper - while ``declaration add-line`` refused exactly that reference.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _other_trader(cli: Callable[..., CliResult]) -> None:
    cli("trader", "add", "--code", "OTHER", "--name", "Other Imports Ltd")
    cli(
        "shipment",
        "add",
        "--reference",
        "SHP-2",
        "--trader",
        "OTHER",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-03-05T09:00:00Z",
    )


class TestTheCopyKeepsTheLicenceRule:
    def test_cloning_onto_another_traders_shipment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _other_trader(cli)
        result = cli("declaration", "clone", "DECL-1", "--number", "DECL-C1", "--shipment", "SHP-2")
        assert result.code != 0
        assert cli("declaration", "show", "--declaration", "DECL-C1").code != 0

    def test_adding_the_same_line_by_hand_is_refused_the_same_way(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _other_trader(cli)
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-C2",
            "--shipment",
            "SHP-2",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-C2",
            "--heading",
            "2202.10",
            "--description",
            "Cans",
            "--quantity",
            "10",
            "--unit-price",
            "0.8",
            "--origin",
            "DE",
            "--licence",
            "LIC-9",
        )
        assert added.code != 0

    def test_cloning_for_the_same_trader_still_works(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "shipment",
            "add",
            "--reference",
            "SHP-3",
            "--trader",
            "ACME",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-03-06T09:00:00Z",
        )
        payload = _json(cli("declaration", "clone", "DECL-1", "--number", "DECL-C3", "--shipment", "SHP-3"))
        assert len(payload["rows"][0]["lines"]) == 2

    def test_the_copy_lands_as_a_draft_with_the_lines(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "shipment",
            "add",
            "--reference",
            "SHP-4",
            "--trader",
            "ACME",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-03-07T09:00:00Z",
        )
        cli("declaration", "clone", "DECL-1", "--number", "DECL-C4", "--shipment", "SHP-4")
        shown = _json(cli("declaration", "show", "--declaration", "DECL-C4"))["rows"][0]
        assert shown["state"] == "draft"
        assert len(shown["lines"]) == 2

    def test_a_duplicate_of_the_same_goods_keeps_working(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "shipment",
            "add",
            "--reference",
            "SHP-5",
            "--trader",
            "ACME",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-03-08T09:00:00Z",
        )
        payload = _json(
            cli(
                "declaration",
                "duplicate",
                "--declaration",
                "DECL-1",
                "--number",
                "DECL-D1",
                "--shipment",
                "SHP-5",
            )
        )
        assert payload["declaration"] == "DECL-D1"

    def test_the_copy_carries_the_references_it_copied(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "shipment",
            "add",
            "--reference",
            "SHP-6",
            "--trader",
            "ACME",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-03-09T09:00:00Z",
        )
        payload = _json(cli("declaration", "clone", "DECL-1", "--number", "DECL-C6", "--shipment", "SHP-6"))
        licences = [line["licence_ref"] for line in payload["rows"][0]["lines"]]
        assert "LIC-9" in licences
