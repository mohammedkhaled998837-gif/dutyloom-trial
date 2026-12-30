"""Filing the same papers on a second declaration.

One bill of lading often covers several declarations, and each is lodged with its own copy of
the reference. Retyping it is where a character goes missing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str, shipment: str = "SHP-1") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", shipment, "--currency", "EUR")
    assert created.code == 0, created.text


def _attach(cli: Callable[..., CliResult], number: str, kind: str, reference: str) -> None:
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
        ).code
        == 0
    )


class TestCopy:
    def test_the_papers_arrive_on_the_second_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        _attach(cli, "DECL-1", "invoice", "INV-1")
        payload = _json(cli("declaration", "copy-documents", "--declaration", "DECL-2", "--from", "DECL-1"))
        assert payload["copied"] == 1
        assert _json(cli("declaration", "documents", "DECL-2"))["documents"] == 1

    def test_the_source_keeps_its_own(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        _attach(cli, "DECL-1", "invoice", "INV-1")
        cli("declaration", "copy-documents", "--declaration", "DECL-2", "--from", "DECL-1")
        assert _json(cli("declaration", "documents", "DECL-1"))["documents"] == 1

    def test_copying_twice_leaves_the_same_file(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        _attach(cli, "DECL-1", "invoice", "INV-1")
        cli("declaration", "copy-documents", "--declaration", "DECL-2", "--from", "DECL-1")
        second = _json(cli("declaration", "copy-documents", "--declaration", "DECL-2", "--from", "DECL-1"))
        assert second["copied"] == 0
        assert second["skipped"] == ["invoice:INV-1"]
        assert _json(cli("declaration", "documents", "DECL-2"))["documents"] == 1

    def test_the_issue_day_and_notes_come_across(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-2")
        assert (
            cli(
                "declaration",
                "attach",
                "--declaration",
                "DECL-1",
                "--kind",
                "certificate",
                "--reference",
                "CO-1",
                "--issued",
                "2026-03-01",
                "--notes",
                "origin DE",
            ).code
            == 0
        )
        cli("declaration", "copy-documents", "--declaration", "DECL-2", "--from", "DECL-1")
        row = _json(cli("declaration", "documents", "DECL-2"))["rows"][0]
        assert row["issued_on"] == "2026-03-01"
        assert row["notes"] == "origin DE"


class TestRefusals:
    def test_a_declaration_cannot_copy_from_itself(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        assert cli("declaration", "copy-documents", "--declaration", "DECL-1", "--from", "DECL-1").code != 0

    def test_another_shipments_papers_are_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        assert (
            cli(
                "shipment",
                "add",
                "--trader",
                "BETA",
                "--reference",
                "SHP-2",
                "--mode",
                "sea",
                "--port",
                "ALEX",
                "--arrival",
                "2026-04-01T09:00:00Z",
            ).code
            == 0
        )
        _draft(cli, "DECL-1")
        _draft(cli, "DECL-9", shipment="SHP-2")
        _attach(cli, "DECL-1", "invoice", "INV-1")
        assert cli("declaration", "copy-documents", "--declaration", "DECL-9", "--from", "DECL-1").code != 0

    def test_a_lodged_target_takes_no_copy(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-2")
        _attach(cli, "DECL-2", "invoice", "INV-2")
        assert cli("declaration", "copy-documents", "--declaration", "DECL-1", "--from", "DECL-2").code != 0

    def test_an_unknown_source_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-1")
        assert cli("declaration", "copy-documents", "--declaration", "DECL-1", "--from", "DECL-404").code != 0
