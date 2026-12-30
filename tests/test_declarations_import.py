"""A batch of declarations typed from a spreadsheet.

The import checks every row before it writes any of them, so a bad row leaves the book exactly
as it was, and a dry run says what the batch would create without writing.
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


def _batch(tmp_path: Path, rows: list[str], name: str = "batch.csv") -> Path:
    path = tmp_path / name
    header = "number,shipment,currency,freight,insurance\n"
    path.write_text(header + "\n".join(rows) + "\n")
    return path


class TestImport:
    def test_a_batch_creates_one_draft_per_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,100,20", "DECL-2,SHP-1,EUR,,"])
        payload = _json(cli("data", "import-declarations", str(path)))
        assert payload["created"] == 2
        assert [row["number"] for row in payload["rows"]] == ["DECL-1", "DECL-2"]

    def test_the_costs_land_on_the_declaration(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,100.50,20"])
        _json(cli("data", "import-declarations", str(path)))
        payload = _json(cli("declaration", "summary", "DECL-1"))
        assert payload["state"] == "draft"
        shown = _json(cli("declaration", "show", "--declaration", "DECL-1"))
        assert shown["rows"][0]["freight"] == "EUR 100.50"
        assert shown["rows"][0]["insurance"] == "EUR 20.00"

    def test_a_dry_run_writes_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,100,20"])
        payload = _json(cli("data", "import-declarations", str(path), "--dry-run"))
        assert payload["dry_run"] is True
        assert payload["would_create"] == 1
        assert cli("declaration", "show", "--declaration", "DECL-1").code != 0

    def test_the_import_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,,"])
        _json(cli("data", "import-declarations", str(path)))
        rows = _json(cli("audit", "list", "--entity", "declaration"))["rows"]
        assert any(row["action"] == "import" for row in rows)


class TestRefusals:
    def test_an_unknown_shipment_stops_the_whole_batch(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,,", "DECL-2,SHP-404,EUR,,"])
        assert cli("data", "import-declarations", str(path)).code != 0
        assert cli("declaration", "show", "--declaration", "DECL-1").code != 0

    def test_a_number_used_twice_in_the_file_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,,", "DECL-1,SHP-1,USD,,"])
        assert cli("data", "import-declarations", str(path)).code != 0

    def test_a_number_already_in_the_book_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        first = _batch(tmp_path, ["DECL-1,SHP-1,EUR,,"], name="first.csv")
        _json(cli("data", "import-declarations", str(first)))
        second = _batch(tmp_path, ["DECL-1,SHP-1,EUR,,"], name="second.csv")
        assert cli("data", "import-declarations", str(second)).code != 0

    def test_a_bad_amount_is_refused_with_its_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _batch(tmp_path, ["DECL-1,SHP-1,EUR,not-money,"])
        result = cli("data", "import-declarations", str(path))
        assert result.code != 0

    def test_a_missing_column_stops_the_file(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "bad.csv"
        path.write_text("number,currency\nDECL-1,EUR\n")
        assert cli("data", "import-declarations", str(path)).code != 0
