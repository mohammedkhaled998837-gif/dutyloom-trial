"""How the customs value of a declaration was built.

A trader looking at a bill asks why the value is higher than the invoice, and the
answer is the freight and insurance apportioned across the lines.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestValuation:
    def test_each_line_carries_its_share(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("declaration", "valuation", "DECL-1"))
        assert len(payload["rows"]) == 2
        for row in payload["rows"]:
            assert row["customs_value_usd"] != "$0.00"

    def test_the_costs_are_the_ones_on_the_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "valuation", "DECL-1"))
        assert payload["freight"] == "EUR 100.00"
        assert payload["insurance"] == "EUR 20.00"
        assert payload["other_costs"] == "EUR 0.00"

    def test_the_totals_add_up(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("declaration", "valuation", "DECL-1"))
        goods = round(float(str(payload["goods_total_usd"]).lstrip("$").replace(",", "")) * 100)
        costs = round(float(str(payload["costs_total_usd"]).lstrip("$").replace(",", "")) * 100)
        customs = round(float(str(payload["customs_value_usd"]).lstrip("$").replace(",", "")) * 100)
        assert goods + costs == customs

    def test_a_line_share_never_exceeds_the_whole(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "valuation", "DECL-1"))
        costs = round(float(str(payload["costs_total_usd"]).lstrip("$").replace(",", "")) * 100)
        shares = sum(
            round(float(str(row["apportioned_costs_usd"]).lstrip("$").replace(",", "")) * 100)
            for row in payload["rows"]
        )
        assert shares == costs

    def test_an_empty_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        assert cli("declaration", "valuation", "DECL-9").code != 0

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "valuation", "NOPE").code != 0
