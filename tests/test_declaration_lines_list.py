"""Each line with what it was charged.

A trader checking the one line they disagree about wants the declared facts and the
charge in the same row.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestLines:
    def test_every_line_is_listed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("declaration", "lines", "DECL-1"))
        assert payload["lines"] == 2
        headings = [row["heading"] for row in payload["rows"]]
        assert headings == ["8471.30", "2202.10"]

    def test_an_assessed_line_carries_its_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "lines", "DECL-1"))
        assert payload["assessed"] is True
        row = payload["rows"][0]
        assert row["duty"] is not None
        assert row["rate"] is not None
        assert row["basis"] is not None

    def test_a_draft_line_has_no_charge_yet(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-9",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "5",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        assert added.code == 0, added.text
        payload = _json(cli("declaration", "lines", "DECL-9"))
        assert payload["assessed"] is False
        row = payload["rows"][0]
        assert row["duty"] is None
        assert row["extended_value"] == "EUR 500.00"

    def test_the_declared_facts_travel_with_the_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(cli("declaration", "lines", "DECL-1"))["rows"][0]
        assert row["quantity"] == "10"
        assert row["origin"] == "DE"
        assert row["unit_price"] == "EUR 900.00"

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "lines", "NOPE").code != 0
