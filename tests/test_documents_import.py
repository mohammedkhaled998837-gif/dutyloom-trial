"""Filing a batch of document references from a spreadsheet.

Every row is checked before any of them is filed, so a bad row leaves the file exactly as it was.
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


def _draft(cli: Callable[..., CliResult], number: str = "DECL-1") -> None:
    assert (
        cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR").code == 0
    )


def _file(tmp_path: Path, rows: list[str], name: str = "documents.csv") -> Path:
    path = tmp_path / name
    path.write_text("declaration,kind,reference,issued,notes\n" + "\n".join(rows) + "\n")
    return path


class TestImport:
    def test_a_batch_files_one_document_per_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,2026-03-01,", "DECL-1,certificate,CO-1,,"])
        payload = _json(cli("data", "import-documents", str(path)))
        assert payload["filed"] == 2
        assert _json(cli("declaration", "documents", "DECL-1"))["documents"] == 2

    def test_the_issue_day_is_kept(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,2026-03-01,"])
        _json(cli("data", "import-documents", str(path)))
        row = _json(cli("declaration", "documents", "DECL-1"))["rows"][0]
        assert row["issued_on"] == "2026-03-01"

    def test_a_dry_run_files_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,,"])
        payload = _json(cli("data", "import-documents", str(path), "--dry-run"))
        assert payload["would_file"] == 1
        assert _json(cli("declaration", "documents", "DECL-1"))["documents"] == 0

    def test_the_import_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,,"])
        _json(cli("data", "import-documents", str(path)))
        rows = _json(cli("audit", "list", "--entity", "declaration_document"))["rows"]
        assert any(row["action"] == "import" for row in rows)


class TestRefusals:
    def test_an_unknown_declaration_stops_the_batch(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,,", "DECL-404,invoice,INV-2,,"])
        assert cli("data", "import-documents", str(path)).code != 0
        assert _json(cli("declaration", "documents", "DECL-1"))["documents"] == 0

    def test_a_reference_twice_in_the_file_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,,", "DECL-1,invoice,INV-1,,"])
        assert cli("data", "import-documents", str(path)).code != 0

    def test_a_lodged_declaration_takes_no_document(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,,"])
        assert cli("data", "import-documents", str(path)).code != 0

    def test_a_bad_issue_day_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, ["DECL-1,invoice,INV-1,not-a-day,"])
        assert cli("data", "import-documents", str(path)).code != 0
