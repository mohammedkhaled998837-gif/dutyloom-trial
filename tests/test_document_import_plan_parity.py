"""The document import's plan is the import, undone.

A plan that skipped the filing could not know a reference was already on the declaration, so it
promised a batch the real run then refused. The dry run now files the papers and rolls back.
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


def _csv(tmp_path: Path, rows: str) -> Path:
    path = tmp_path / "documents.csv"
    path.write_text("declaration,kind,reference\n" + rows, encoding="utf-8")
    return path


def _draft(cli: Callable[..., CliResult], number: str = "DECL-D") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text


def _filed(cli: Callable[..., CliResult]) -> list[dict[str, object]]:
    return list(_json(cli("declaration", "documents", "DECL-D"))["rows"])


class TestPlanMatchesRun:
    def test_the_plan_files_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _csv(tmp_path, "DECL-D,invoice,INV-1\n")
        payload = _json(cli("data", "import-documents", str(path), "--dry-run"))
        assert payload["would_file"] == 1
        assert _filed(cli) == []

    def test_the_plan_refuses_a_duplicate_the_run_would_refuse(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        first = _csv(tmp_path, "DECL-D,invoice,INV-1\n")
        assert cli("data", "import-documents", str(first)).code == 0
        again = _csv(tmp_path, "DECL-D,invoice,INV-1\n")
        assert cli("data", "import-documents", str(again), "--dry-run").code != 0

    def test_the_plan_counts_the_same_rows_the_run_files(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _csv(tmp_path, "DECL-D,invoice,INV-1\nDECL-D,packing-list,PL-1\n")
        plan = _json(cli("data", "import-documents", str(path), "--dry-run"))
        run = _json(cli("data", "import-documents", str(path)))
        assert plan["would_file"] == run["filed"]

    def test_the_plan_rows_carry_what_would_be_filed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _csv(tmp_path, "DECL-D,invoice,INV-1\n")
        row = _json(cli("data", "import-documents", str(path), "--dry-run"))["rows"][0]
        assert row["kind"] == "invoice"
        assert row["reference"] == "INV-1"

    def test_a_second_plan_after_a_real_import_sees_the_duplicate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _csv(tmp_path, "DECL-D,invoice,INV-1\n")
        assert cli("data", "import-documents", str(path)).code == 0
        assert cli("data", "import-documents", str(path), "--dry-run").code != 0
