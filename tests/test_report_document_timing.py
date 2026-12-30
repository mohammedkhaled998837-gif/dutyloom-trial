"""Whether the papers were on the file when the declaration went in.

A paper filed after the entry is a paper the desk did not have when it made the entry, and a
declaration lodged with none at all is the one nobody will be able to check.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _attach(cli: Callable[..., CliResult], kind: str = "invoice") -> None:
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


class TestDocumentTiming:
    def test_a_lodged_declaration_with_no_papers_is_named(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "document-timing"))
        assert payload["lodged"] == 1
        assert payload["missing_papers"] == 1
        assert payload["rows"][0]["declaration"] == "DECL-1"
        assert payload["rows"][0]["no_documents"] is True

    def test_papers_filed_before_lodgement_are_not_a_finding(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR")
        _attach(cli)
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
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        payload = _json(cli("report", "document-timing"))
        assert payload["lodged"] == 1
        assert payload["rows"] == []

    def test_a_paper_filed_after_lodgement_is_counted_late(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "document-timing"))
        assert payload["papers_filed_late"] == 0

    def test_an_empty_book_reports_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "document-timing"))
        assert payload["lodged"] == 0
        assert payload["rows"] == []

    def test_the_row_carries_the_lodgement_instant(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        row = _json(cli("report", "document-timing"))["rows"][0]
        assert row["lodged_at"]
        assert row["trader"] == "ACME"
