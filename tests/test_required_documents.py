"""The documents the lodgement desk of a regime asks for.

What goes with a declaration is the authority's rule, not this tool's, so the list is imported:
an empty list demands nothing, and a configured list is asked at lodgement and in the checks.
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


def _line(cli: Callable[..., CliResult]) -> None:
    assert (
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
        ).code
        == 0
    )


def _attach(cli: Callable[..., CliResult], kind: str) -> None:
    assert (
        cli(
            "declaration",
            "attach",
            "--declaration",
            "DECL-1",
            "--kind",
            kind,
            "--reference",
            f"{kind.upper()}-1",
        ).code
        == 0
    )


def _checks(cli: Callable[..., CliResult]) -> dict[str, bool]:
    result = cli("declaration", "readiness", "--declaration", "DECL-1")
    assert result.payload is not None, result.text
    rows = result.payload["checks"]
    return {str(row["check"]): bool(row["ok"]) for row in rows}


class TestRequiredDocuments:
    def test_nothing_is_demanded_until_it_is_configured(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli)
        assert "documents" not in _checks(cli)

    def test_the_list_is_imported_and_kept(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-required-documents", "--kind", "invoice", "--kind", "Certificate").code == 0
        payload = _json(cli("config", "show"))
        assert payload["required_documents"] == ["certificate", "invoice"]

    def test_a_missing_document_fails_the_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        _line(cli)
        assert _checks(cli)["documents"] is False

    def test_filing_it_passes_the_check(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        _line(cli)
        _attach(cli, "invoice")
        assert _checks(cli)["documents"] is True

    def test_lodgement_refuses_while_a_document_is_missing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        _line(cli)
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code != 0

    def test_lodgement_goes_through_once_it_is_filed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        _line(cli)
        _attach(cli, "invoice")
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0

    def test_clearing_the_list_demands_nothing_again(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        assert cli("config", "set-required-documents").code == 0
        assert _json(cli("config", "show"))["required_documents"] == []

    def test_a_kind_that_is_not_a_code_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-required-documents", "--kind", "bill of lading").code != 0
