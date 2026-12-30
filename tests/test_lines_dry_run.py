"""A line import that runs for real and is then undone."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult

HEADER = "heading,description,quantity,unit_price,origin\n"


def _file(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "lines.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def _draft(cli: Callable[..., CliResult]) -> None:
    created = cli(
        "declaration",
        "create",
        "--number",
        "DECL-DRY",
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        "10",
        "--insurance",
        "1",
    )
    assert created.code == 0, created.text


class TestLinesDryRun:
    def test_a_dry_run_reports_the_lines_it_would_add(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, "8471.30,Laptops,10,900,DE\n")
        result = cli("data", "import-lines", "--declaration", "DECL-DRY", str(path), "--dry-run")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["dry_run"] is True
        assert result.payload["imported"] == 1

    def test_a_dry_run_leaves_the_declaration_empty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, "8471.30,Laptops,10,900,DE\n")
        cli("data", "import-lines", "--declaration", "DECL-DRY", str(path), "--dry-run")
        shown = cli("declaration", "show", "--declaration", "DECL-DRY")
        assert shown.payload is not None
        assert shown.payload["rows"][0]["lines"] == []

    def test_a_real_import_keeps_the_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, "8471.30,Laptops,10,900,DE\n")
        assert cli("data", "import-lines", "--declaration", "DECL-DRY", str(path)).code == 0
        shown = cli("declaration", "show", "--declaration", "DECL-DRY")
        assert shown.payload is not None
        assert len(shown.payload["rows"][0]["lines"]) == 1

    def test_a_dry_run_still_reports_a_bad_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _draft(cli)
        path = _file(tmp_path, "0000.00,Unknown thing,1,1,DE\n")
        result = cli("data", "import-lines", "--declaration", "DECL-DRY", str(path), "--dry-run")
        assert result.code == 2
        shown = cli("declaration", "show", "--declaration", "DECL-DRY")
        assert shown.payload is not None
        assert shown.payload["rows"][0]["lines"] == []
