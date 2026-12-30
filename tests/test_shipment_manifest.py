"""What is actually on the consignment.

The shipment row says a vessel is coming; the manifest says what is in it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestManifest:
    def test_an_empty_shipment_reads_empty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "manifest", "SHP-1"))
        assert payload["shipment"] == "SHP-1"
        assert payload["headings"] == 0
        assert payload["value_total"] == "$0.00"

    def test_the_headings_on_the_declaration_are_listed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "manifest", "SHP-1"))
        headings = [row["heading"] for row in payload["rows"]]
        assert sorted(headings) == ["2202.10", "8471.30"]

    def test_the_quantity_is_the_sum_of_the_lines(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "manifest", "SHP-1"))
        laptop = next(row for row in payload["rows"] if row["heading"] == "8471.30")  # type: ignore[index,union-attr]
        assert laptop["quantity"] == "10"

    def test_the_declaration_appears_with_its_value(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "manifest", "SHP-1"))
        assert len(payload["declarations"]) == 1
        row = payload["declarations"][0]
        assert row["number"] == "DECL-1"
        assert row["lines"] == 2

    def test_the_value_total_adds_up(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("shipment", "manifest", "SHP-1"))
        assert payload["value_total"] != "$0.00"
        rows_total = sum(
            round(float(str(row["value"]).lstrip("$").replace(",", "")) * 100) for row in payload["rows"]
        )
        assert rows_total == round(float(str(payload["value_total"]).lstrip("$").replace(",", "")) * 100)

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "manifest", "NOPE").code != 0
