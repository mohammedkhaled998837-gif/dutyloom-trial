"""The declarations raised against one consignment.

A shipment is cleared only when every declaration against it is released, so the
desk asks which ones are still open and what they come to.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestDeclarations:
    def test_an_empty_shipment_has_none(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("shipment", "declarations", "SHP-1"))
        assert payload["declarations"] == 0
        assert payload["rows"] == []

    def test_a_lodged_declaration_is_open_with_its_total(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "declarations", "SHP-1"))
        assert payload["declarations"] == 1
        row = payload["rows"][0]
        assert row["number"] == "DECL-1"
        assert row["state"] == "assessed"
        assert row["total"] == lodged["total"]
        assert row["open"] is True

    def test_the_outstanding_is_the_unpaid_part(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "declarations", "SHP-1"))
        assert payload["outstanding"] == lodged["total"]

    def test_a_voided_declaration_is_not_open(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        assert (
            cli("declaration", "discard", "--declaration", "DECL-1", "--reason", "wrong shipment").code == 0
        )
        assert _json(cli("shipment", "declarations", "SHP-1"))["declarations"] == 0

    def test_a_draft_counts_as_open(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        created = cli(
            "declaration", "create", "--number", "DECL-9", "--shipment", "SHP-1", "--currency", "EUR"
        )
        assert created.code == 0, created.text
        payload = _json(cli("shipment", "declarations", "SHP-1"))
        assert payload["open"] == 1
        assert payload["rows"][0]["state"] == "draft"

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "declarations", "NOPE").code != 0
