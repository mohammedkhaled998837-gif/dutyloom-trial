"""The declarations that carry the most duty, and their share of the book."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestDutyByDeclarationCommand:
    def test_an_empty_book_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "duty-by-declaration"))
        assert payload["counted"] == 0
        assert payload["book_total"] == "$0.00"
        assert payload["rows"] == []

    def test_an_assessed_declaration_is_the_whole_book(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-declaration"))
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["total"] == lodged["total"]
        assert row["lines"] == 2
        assert row["share"] == 1.0
        assert payload["counted"] == 1
        assert payload["book_total"] == lodged["total"]
        assert payload["shown_total"] == lodged["total"]

    def test_a_limit_keeps_the_share_honest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "duty-by-declaration", "--limit", "1"))
        assert payload["shown_total"] == lodged["total"]
        assert payload["shown_share"] == 1.0
        assert len(payload["rows"]) == 1

    def test_the_limit_has_to_be_positive(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "duty-by-declaration", "--limit", "0").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "duty-by-declaration", "--trader", "NOPE").code == 2

    def test_a_draft_without_an_assessment_is_not_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "declaration",
                "create",
                "--number",
                "DECL-9",
                "--shipment",
                "SHP-1",
                "--currency",
                "EUR",
                "--freight",
                "100",
                "--insurance",
                "20",
            ).code
            == 0
        )
        payload = _json(cli("report", "duty-by-declaration"))
        assert payload["counted"] == 0
        assert payload["rows"] == []
