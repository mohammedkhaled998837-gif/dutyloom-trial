"""The documents a declaration is lodged with.

Customs does not take a declaration on its own: the invoice, the bill of lading and the
certificate go with it, and the desk checks them by the reference on their face.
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


def _attach(
    cli: Callable[..., CliResult],
    kind: str = "invoice",
    reference: str = "INV-2026-14",
    *extra: str,
) -> CliResult:
    return cli(
        "declaration",
        "attach",
        "--declaration",
        "DECL-1",
        "--kind",
        kind,
        "--reference",
        reference,
        *extra,
    )


class TestAttach:
    def test_a_document_is_filed_on_the_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _attach(cli).code == 0
        payload = _json(cli("declaration", "documents", "DECL-1"))
        assert payload["documents"] == 1
        assert payload["rows"][0]["kind"] == "invoice"
        assert payload["rows"][0]["reference"] == "INV-2026-14"

    def test_the_issue_day_and_notes_are_kept(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _attach(cli, "certificate", "CO-9", "--issued", "2026-03-01", "--notes", "origin DE").code == 0
        row = _json(cli("declaration", "documents", "DECL-1"))["rows"][0]
        assert row["issued_on"] == "2026-03-01"
        assert row["notes"] == "origin DE"

    def test_several_kinds_are_listed_together(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _attach(cli, "invoice", "INV-1")
        _attach(cli, "bill-of-lading", "BL-7")
        payload = _json(cli("declaration", "documents", "DECL-1"))
        assert payload["documents"] == 2
        assert payload["kinds"] == ["bill-of-lading", "invoice"]

    def test_filing_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _attach(cli)
        rows = _json(cli("audit", "list", "--entity", "declaration_document"))["rows"]
        assert any(row["action"] == "attach" for row in rows)

    def test_a_document_is_removed_again(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        attached = _json(_attach(cli))
        assert (
            cli(
                "declaration", "detach", "--declaration", "DECL-1", "--document", str(attached["document"])
            ).code
            == 0
        )
        assert _json(cli("declaration", "documents", "DECL-1"))["documents"] == 0


class TestRefusals:
    def test_the_same_reference_twice_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _attach(cli).code == 0
        assert _attach(cli).code != 0

    def test_a_lodged_declaration_takes_no_new_document(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _attach(cli).code != 0

    def test_an_empty_reference_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert _attach(cli, "invoice", "   ").code != 0

    def test_a_document_on_another_declaration_is_not_removed_here(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        _draft(cli, "DECL-2")
        attached = _json(_attach(cli))
        assert (
            cli(
                "declaration", "detach", "--declaration", "DECL-2", "--document", str(attached["document"])
            ).code
            != 0
        )

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _attach(cli).code != 0
