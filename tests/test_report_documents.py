"""The documents filed in a period, as a register rather than a list.

The question that comes later is what was filed in March and with what, so the register names
the declaration and the trader behind each paper and counts them by kind.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _period(days: int = 1) -> tuple[str, str]:
    now = datetime.now(tz=UTC)
    return (now - timedelta(days=days)).isoformat(), (now + timedelta(days=1)).isoformat()


def _register(cli: Callable[..., CliResult], days: int = 1) -> dict[str, Any]:
    start, end = _period(days)
    return _json(cli("report", "documents", "--since", start, "--until", end))


def _draft(cli: Callable[..., CliResult], number: str = "DECL-1") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _attach(cli: Callable[..., CliResult], kind: str, reference: str, number: str = "DECL-1") -> None:
    assert (
        cli(
            "declaration",
            "attach",
            "--declaration",
            number,
            "--kind",
            kind,
            "--reference",
            reference,
            "--issued",
            "2026-03-01",
        ).code
        == 0
    )


class TestDocumentRegister:
    def test_an_empty_period_reports_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _register(cli)
        assert payload["documents"] == 0
        assert payload["kinds"] == []

    def test_a_filed_document_appears_with_its_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _attach(cli, "invoice", "INV-1")
        payload = _register(cli)
        assert payload["documents"] == 1
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["kind"] == "invoice"
        assert row["issued_on"] == "2026-03-01"

    def test_the_kinds_are_counted(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _attach(cli, "invoice", "INV-1")
        _attach(cli, "invoice", "INV-2")
        _attach(cli, "certificate", "CO-1")
        payload = _register(cli)
        assert payload["kinds"][0] == {
            "kind": "invoice",
            "documents": 2,
            "declarations": 1,
            "traders": 1,
        }
        assert payload["kinds"][1]["kind"] == "certificate"

    def test_two_declarations_are_counted_separately(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _draft(cli, "DECL-2")
        _attach(cli, "invoice", "INV-1", "DECL-1")
        _attach(cli, "invoice", "INV-2", "DECL-2")
        totals = _register(cli)["kinds"][0]
        assert totals["documents"] == 2
        assert totals["declarations"] == 2

    def test_a_period_that_ends_before_it_starts_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        now = datetime.now(tz=UTC)
        assert (
            cli(
                "report",
                "documents",
                "--since",
                (now + timedelta(days=1)).isoformat(),
                "--until",
                (now - timedelta(days=1)).isoformat(),
            ).code
            != 0
        )
