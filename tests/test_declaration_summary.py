"""One declaration's position, answered on a single screen.

A broker on the phone is asked where a declaration stands, and the answer is the state, the
goods, the charge, what has been paid and whether an inspection is holding it.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str) -> None:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text


class TestSummary:
    def test_a_draft_reports_its_lines_and_no_charge(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR"
            ).code
            == 0
        )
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
        )
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["state"] == "draft"
        assert payload["lines"] == 1
        assert payload["quantity"] == "10"
        assert payload["goods_value"] == "$9,000.00"
        assert payload["assessed"] is False
        assert payload["outstanding"] == "$0.00"

    def test_an_assessed_declaration_reports_its_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["assessed"] is True
        assert payload["total"] == "$889.83"
        assert payload["outstanding"] == "$889.83"

    def test_the_outstanding_is_the_ledgers_number(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "300.00")
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["paid"] == "$300.00"
        assert payload["outstanding"] == "$589.83"

    def test_the_trader_and_shipment_are_named(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["trader"] == "ACME"
        assert payload["shipment"] == "SHP-1"

    def test_a_draft_names_where_it_may_go_next(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert "paid" in payload["next"]
        assert "void" in payload["next"]

    def test_a_hold_shows_with_its_reason_and_deadline(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection").code == 0
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["held"] is True
        assert payload["hold_reason"] == "inspection"
        assert payload["hold_deadline"] is not None
        assert payload["state"] == "on_hold"

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "summary", "DECL-404").code != 0
