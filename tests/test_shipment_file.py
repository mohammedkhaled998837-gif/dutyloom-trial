"""The whole file for one consignment, in one answer.

A carrier or an authority asking about a shipment wants the file: what the consignment is, which
declarations are on it, what is charged and owed, what papers are filed and what is missing.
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
    assert (
        cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR").code == 0
    )


class TestShipmentFile:
    def test_the_header_names_the_consignment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "file", "SHP-1"))
        assert payload["shipment"] == "SHP-1"
        assert payload["trader"] == "ACME"
        assert payload["mode"] == "sea"
        assert payload["port"] == "ALEX"

    def test_a_draft_appears_with_no_charge(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("shipment", "file", "SHP-1"))
        assert payload["declarations"] == 1
        assert payload["rows"][0]["state"] == "draft"
        assert payload["charge"] == "$0.00"

    def test_an_assessed_declaration_carries_its_charge_and_papers(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(cli("shipment", "file", "SHP-1"))["rows"][0]
        assert row["total"] == "$889.83"
        assert row["outstanding"] == "$889.83"
        assert row["documents"] == 0

    def test_a_required_document_shows_as_missing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        payload = _json(cli("shipment", "file", "SHP-1"))
        assert payload["missing_documents"] == 1
        assert payload["rows"][0]["missing_documents"] == ["invoice"]

    def test_a_filed_document_counts(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        assert (
            cli(
                "declaration",
                "attach",
                "--declaration",
                "DECL-1",
                "--kind",
                "invoice",
                "--reference",
                "INV-1",
            ).code
            == 0
        )
        assert _json(cli("shipment", "file", "SHP-1"))["rows"][0]["documents"] == 1

    def test_a_deferred_charge_shows_the_bond_room_it_uses(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert (
            cli(
                "bond",
                "add",
                "--trader",
                "ACME",
                "--reference",
                "BOND-1",
                "--kind",
                "surety",
                "--limit",
                "5000",
                "--valid-until",
                "2027-01-01T00:00:00Z",
            ).code
            == 0
        )
        assert (
            cli("bond", "defer", "--bond", "BOND-1", "--declaration", "DECL-1", "--amount", "600").code == 0
        )
        row = _json(cli("shipment", "file", "SHP-1"))["rows"][0]
        assert row["deferred"] == "$600.00"


class TestRefusals:
    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "file", "SHP-404").code != 0
