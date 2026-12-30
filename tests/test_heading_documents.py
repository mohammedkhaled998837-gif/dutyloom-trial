"""The papers one heading asks for on top of the regime's own list.

Some goods need a paper the rest do not - a health certificate for food, an analysis sheet for
chemicals - and the authority says which. The mapping is imported as heading code to kinds.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft_with_line(cli: Callable[..., CliResult], heading: str = "8471.30") -> None:
    assert (
        cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR").code
        == 0
    )
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-1",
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


def _documents_check(cli: Callable[..., CliResult]) -> dict[str, Any]:
    result = cli("declaration", "readiness", "--declaration", "DECL-1")
    assert result.payload is not None
    rows = result.payload["checks"]
    return next(row for row in rows if row["check"] == "documents")


class TestHeadingDocuments:
    def test_the_mapping_is_saved_and_shown(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "config", "set-heading-documents", "--heading", "2202.10", "--kind", "health-certificate"
            ).code
            == 0
        )
        payload = _json(cli("config", "show"))
        assert payload["heading_documents"] == {"2202.10": ["health-certificate"]}

    def test_a_heading_with_no_mapping_asks_for_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft_with_line(cli)
        result = cli("declaration", "readiness", "--declaration", "DECL-1")
        assert result.payload is not None
        assert all(row["check"] != "documents" for row in result.payload["checks"])

    def test_a_missing_heading_paper_fails_the_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft_with_line(cli)
        assert _documents_check(cli)["ok"] is False

    def test_filing_it_passes_the_check(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft_with_line(cli)
        _attach(cli, "analysis-sheet")
        assert _documents_check(cli)["ok"] is True

    def test_a_paper_for_another_heading_does_not_count(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft_with_line(cli, heading="8471.30")
        _attach(cli, "invoice")
        assert _documents_check(cli)["ok"] is False

    def test_lodgement_refuses_while_the_heading_paper_is_missing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        _draft_with_line(cli)
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code != 0

    def test_clearing_the_mapping_asks_for_nothing_again(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis-sheet")
        assert cli("config", "set-heading-documents", "--heading", "8471.30").code == 0
        assert _json(cli("config", "show"))["heading_documents"] == {}


class TestRefusals:
    def test_an_unknown_heading_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-heading-documents", "--heading", "0000.00", "--kind", "invoice").code != 0

    def test_a_kind_that_is_not_a_code_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli("config", "set-heading-documents", "--heading", "8471.30", "--kind", "analysis sheet").code
            != 0
        )
