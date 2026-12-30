"""Which open declarations are waiting on a document the desk asks for.

The readiness check answers that for one declaration; this report answers it for the book, so
the missing papers can be collected in one pass.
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


def _attach(cli: Callable[..., CliResult], kind: str, number: str = "DECL-1") -> None:
    assert (
        cli(
            "declaration",
            "attach",
            "--declaration",
            number,
            "--kind",
            kind,
            "--reference",
            f"{kind.upper()}-1",
        ).code
        == 0
    )


class TestDocumentGaps:
    def test_nothing_is_demanded_so_nothing_is_reported(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("report", "document-gaps"))
        assert payload["required"] == []
        assert payload["gaps"] == 0

    def test_a_draft_without_the_paper_is_a_gap(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        payload = _json(cli("report", "document-gaps"))
        assert payload["gaps"] == 1
        assert payload["rows"][0]["declaration"] == "DECL-1"
        assert payload["rows"][0]["missing"] == ["invoice"]

    def test_filing_the_paper_closes_the_gap(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        _attach(cli, "invoice")
        assert _json(cli("report", "document-gaps"))["gaps"] == 0

    def test_two_kinds_are_both_named(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("config", "set-required-documents", "--kind", "invoice", "--kind", "certificate")
        _draft(cli)
        _attach(cli, "invoice")
        payload = _json(cli("report", "document-gaps"))
        assert payload["rows"][0]["missing"] == ["certificate"]
        assert payload["rows"][0]["filed"] == ["invoice"]

    def test_the_trader_is_named_on_the_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        assert _json(cli("report", "document-gaps"))["rows"][0]["trader"] == "ACME"

    def test_a_lodged_declaration_is_not_reported(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        payload = _json(cli("report", "document-gaps"))
        assert payload["gaps"] == 0
