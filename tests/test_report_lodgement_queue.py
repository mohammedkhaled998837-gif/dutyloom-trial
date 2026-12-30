"""The desk's morning list: what can be lodged now, and what is holding the rest.

Every row is the readiness answer the lodgement itself would give, so the queue cannot say a
declaration is ready and then have the desk refuse it.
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


def _line(cli: Callable[..., CliResult], number: str = "DECL-1") -> None:
    assert (
        cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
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


class TestLodgementQueue:
    def test_an_empty_book_has_an_empty_queue(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "lodgement-queue"))
        assert payload["declarations"] == 0
        assert payload["ready_rows"] == []

    def test_a_draft_with_a_line_is_ready(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli)
        payload = _json(cli("report", "lodgement-queue"))
        assert payload["ready"] == 1
        assert payload["ready_rows"][0]["declaration"] == "DECL-1"

    def test_a_draft_without_lines_is_blocked_and_says_why(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("report", "lodgement-queue"))
        assert payload["blocked"] == 1
        assert "lines" in payload["blocked_rows"][0]["waiting_on"]

    def test_a_missing_document_blocks_the_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-required-documents", "--kind", "invoice")
        _draft(cli)
        _line(cli)
        payload = _json(cli("report", "lodgement-queue"))
        assert payload["ready"] == 0
        assert "documents" in payload["blocked_rows"][0]["waiting_on"]

    def test_the_row_names_the_trader_and_the_shipment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli)
        row = _json(cli("report", "lodgement-queue"))["ready_rows"][0]
        assert row["trader"] == "ACME"
        assert row["shipment"] == "SHP-1"
        assert row["arrived_on"]

    def test_a_lodged_declaration_leaves_the_queue(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "lodgement-queue"))
        assert payload["declarations"] == 0

    def test_the_rows_lists_ready_before_blocked(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _line(cli)
        _draft(cli, "DECL-2")
        payload = _json(cli("report", "lodgement-queue"))
        assert [row["ready"] for row in payload["rows"]] == [True, False]
