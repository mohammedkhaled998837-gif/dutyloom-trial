"""A write never lands on a file that is already there unless it was asked to.

An export is the only copy of what it wrote, and the file it would land on is somebody's work.
Every path that writes - the seven exports, the audit dump and the backup - refuses an existing
file and names the flag that replaces it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.paths import require_writable
from tests.conftest import CliResult
from tests.factories import Factories

OLD = "the file that was already here\n"


def _kept(path: Path) -> bool:
    return path.exists() and path.read_text(encoding="utf-8") == OLD


class TestTheRule:
    def test_an_existing_file_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "out.csv"
        path.write_text(OLD, encoding="utf-8")
        with pytest.raises(DutyloomError) as caught:
            require_writable(path)
        assert caught.value.code is ErrorCode.FILE_WRITE_FAILED

    def test_the_refusal_names_the_file_and_the_flag(self, tmp_path: Path) -> None:
        path = tmp_path / "out.csv"
        path.write_text(OLD, encoding="utf-8")
        with pytest.raises(DutyloomError) as caught:
            require_writable(path)
        assert caught.value.details["path"] == str(path)
        assert caught.value.details["force_flag"] == "--force"

    def test_force_lets_it_through(self, tmp_path: Path) -> None:
        path = tmp_path / "out.csv"
        path.write_text(OLD, encoding="utf-8")
        require_writable(path, force=True)

    def test_a_new_path_is_always_writable(self, tmp_path: Path) -> None:
        require_writable(tmp_path / "fresh.csv")


class TestEveryExportRefuses:
    def test_export_declarations(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        make.lodged()
        path = tmp_path / "declarations.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-declarations", str(path)).code != 0
        assert _kept(path)

    def test_export_lines(self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path) -> None:
        make.lodged()
        path = tmp_path / "lines.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-lines", str(path)).code != 0
        assert _kept(path)

    def test_export_payments(self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path) -> None:
        make.payment()
        path = tmp_path / "payments.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-payments", str(path)).code != 0
        assert _kept(path)

    def test_export_documents(self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path) -> None:
        make.lodged()
        path = tmp_path / "documents.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-documents", str(path)).code != 0
        assert _kept(path)

    def test_export_disputes(self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path) -> None:
        make.lodged()
        path = tmp_path / "disputes.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-disputes", str(path)).code != 0
        assert _kept(path)

    def test_export_certificates(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        make.lodged()
        path = tmp_path / "certificates.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-certificates", str(path)).code != 0
        assert _kept(path)

    def test_export_inspections(self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path) -> None:
        make.lodged()
        path = tmp_path / "inspections.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-inspections", str(path)).code != 0
        assert _kept(path)

    def test_audit_export(self, cli: Callable[..., CliResult], tmp_path: Path) -> None:
        path = tmp_path / "audit.jsonl"
        path.write_text(OLD, encoding="utf-8")
        assert cli("audit", "export", str(path)).code != 0
        assert _kept(path)

    def test_backup(self, cli: Callable[..., CliResult], tmp_path: Path) -> None:
        path = tmp_path / "backup.db"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "backup", str(path)).code != 0
        assert _kept(path)


class TestForceWritesTheFile:
    def test_export_declarations_with_force(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        make.lodged()
        path = tmp_path / "declarations.csv"
        path.write_text(OLD, encoding="utf-8")
        assert cli("data", "export-declarations", str(path), "--force").code == 0
        assert not _kept(path)
        assert "number" in path.read_text(encoding="utf-8")

    def test_a_fresh_path_needs_no_force(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: Path
    ) -> None:
        make.lodged()
        path = tmp_path / "fresh.csv"
        assert cli("data", "export-declarations", str(path)).code == 0
        assert path.exists()
