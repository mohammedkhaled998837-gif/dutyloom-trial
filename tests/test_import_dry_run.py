"""Validating a schedule file without loading it."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult

HEADER = "code,description,unit,basis,ad_valorem_rate\n"


def _file(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "schedule.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


class TestDryRun:
    def test_a_dry_run_reports_what_would_be_created(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, "9999.99,Widgets,pcs,ad_valorem,5%\n")
        result = cli("data", "import-tariff", str(path), "--dry-run")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["dry_run"] is True
        assert result.payload["planned"] == ["9999.99"]
        assert result.payload["created"] == 0

    def test_a_dry_run_writes_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, "9999.99,Widgets,pcs,ad_valorem,5%\n")
        cli("data", "import-tariff", str(path), "--dry-run")
        assert cli("tariff", "show", "9999.99").code == 2

    def test_a_real_import_creates_the_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, "9999.99,Widgets,pcs,ad_valorem,5%\n")
        assert cli("data", "import-tariff", str(path)).code == 0
        assert cli("tariff", "show", "9999.99").code == 0

    def test_a_dry_run_still_reports_duplicates(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, "8471.30,Portable computers,pcs,ad_valorem,8%\n")
        result = cli("data", "import-tariff", str(path), "--dry-run")
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["planned"] == []
        assert result.payload["skipped"][0]["row"] == 2

    def test_a_bad_row_fails_the_dry_run_too(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, "9999.99,Widgets,pcs,ad_valorem,\n")
        assert cli("data", "import-tariff", str(path), "--dry-run").code == 2

    def test_the_planned_rows_are_shown_like_created_ones(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, "9999.99,Widgets,pcs,ad_valorem,5%\n")
        result = cli("data", "import-tariff", str(path), "--dry-run")
        assert result.payload is not None
        assert result.first()["code"] == "9999.99"
