"""The heading document rules read as a list, with who is short of a paper.

A rule that lives only in the settings is a rule nobody audits, so the mapping is reported
beside the open declarations waiting on it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-1", heading: str = "8471.30") -> None:
    assert (
        cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR").code == 0
    )
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            heading,
            "--description",
            "Goods",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        ).code
        == 0
    )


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


class TestHeadingDocumentsReport:
    def test_no_mapping_reports_nothing(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "heading-documents"))
        assert payload["headings"] == 0

    def test_a_heading_rule_is_listed(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        payload = _json(cli("report", "heading-documents"))
        assert payload["headings"] == 1
        assert payload["rows"][0]["kinds"] == ["analysis-sheet"]

    def test_a_declaration_short_of_the_paper_is_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft(cli)
        payload = _json(cli("report", "heading-documents"))
        assert payload["rows"][0]["missing_declarations"] == ["DECL-1"]
        assert payload["missing_declarations"] == 1

    def test_filing_the_paper_clears_the_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft(cli)
        _attach(cli, "analysis-sheet")
        payload = _json(cli("report", "heading-documents"))
        assert payload["rows"][0]["missing_declarations"] == []
        assert payload["rows"][0]["open_declarations"] == 1

    def test_a_declaration_on_another_heading_is_not_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft(cli, heading="2202.10")
        payload = _json(cli("report", "heading-documents"))
        assert payload["rows"][0]["open_declarations"] == 0


class TestGapReportAgrees:
    def test_the_gap_report_now_sees_a_heading_paper(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft(cli)
        payload = _json(cli("report", "document-gaps"))
        assert payload["gaps"] == 1
        assert payload["rows"][0]["missing"] == ["analysis-sheet"]

    def test_the_regime_list_still_applies_too(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft(cli)
        missing = _json(cli("report", "document-gaps"))["rows"][0]["missing"]
        assert missing == ["analysis-sheet", "invoice"]
