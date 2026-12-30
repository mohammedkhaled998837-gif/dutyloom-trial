"""The exports an audit pack asks for: the documents filed and the disputes argued.

Exports never re-derive money. They write the stored rows, so what a client receives matches
what the tool holds.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult]) -> None:
    created = cli("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _attach(cli: Callable[..., CliResult]) -> None:
    assert (
        cli(
            "declaration",
            "attach",
            "--declaration",
            "DECL-1",
            "--kind",
            "invoice",
            "--reference",
            "INV-1",
            "--issued",
            "2026-03-01",
        ).code
        == 0
    )


class TestExportDocuments:
    def test_the_header_and_the_filed_document(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        _attach(cli)
        path = tmp_path / "documents.csv"
        payload = _json(cli("data", "export-documents", str(path)))
        assert payload["rows"][0]["rows"] == 1
        text = path.read_text()
        assert text.splitlines()[0] == "kind,reference,declaration,trader_code,issued_on,filed_at,notes"
        assert "invoice,INV-1,DECL-1,ACME,2026-03-01" in text

    def test_an_empty_book_writes_only_the_header(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "documents.csv"
        payload = _json(cli("data", "export-documents", str(path)))
        assert payload["rows"][0]["rows"] == 0
        assert len(path.read_text().strip().splitlines()) == 1


class TestExportDisputes:
    def test_a_dispute_carries_its_reason_and_note_count(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        opened = cli("dispute", "open", "--declaration", "DECL-1", "--reason", "wrong heading")
        assert opened.code == 0
        assert opened.payload is not None
        dispute_id = str(opened.payload["rows"][0]["id"])
        cli("dispute", "note", "--dispute", dispute_id, "--text", "letter of 3 March")
        path = tmp_path / "disputes.csv"
        payload = _json(cli("data", "export-disputes", str(path)))
        assert payload["rows"][0]["rows"] == 1
        text = path.read_text()
        assert text.splitlines()[0].startswith("id,declaration,trader_code,state,reason")
        assert "wrong heading" in text
        assert ",1," in text

    def test_a_resolved_dispute_carries_the_words_that_closed_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        opened = cli("dispute", "open", "--declaration", "DECL-1", "--reason", "wrong heading")
        assert opened.payload is not None
        dispute_id = str(opened.payload["rows"][0]["id"])
        cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "reassessed at 0%")
        path = tmp_path / "disputes.csv"
        _json(cli("data", "export-disputes", str(path)))
        assert "reassessed at 0%" in path.read_text()

    def test_an_empty_book_writes_only_the_header(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "disputes.csv"
        payload = _json(cli("data", "export-disputes", str(path)))
        assert payload["rows"][0]["rows"] == 0
        assert len(path.read_text().strip().splitlines()) == 1


class TestTheSplitKeptTheCommands:
    def test_health_still_answers(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("data", "health")
        assert result.payload is not None
        assert "healthy" in result.payload

    def test_invariants_still_answer(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("data", "invariants")
        assert result.payload is not None
        assert "holds" in result.payload

    def test_metrics_still_answer(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("data", "metrics"))
        assert "counters" in payload
