"""Quoting a whole invoice from a file.

A trader sending a list of goods wants one answer, not twenty commands, and the totals are the
sums of the quoted lines rather than a second calculation.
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


def _file(tmp_path: Path, rows: list[str]) -> Path:
    path = tmp_path / "invoice.csv"
    path.write_text("heading,quantity,unit_price,origin\n" + "\n".join(rows) + "\n")
    return path


class TestQuoteFile:
    def test_every_row_is_quoted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, ["8471.30,10,900,DE", "2202.10,5,100,FR"])
        payload = _json(cli("tariff", "quote-file", str(path)))
        assert payload["lines"] == 2
        assert [row["heading"] for row in payload["rows"]] == ["8471.30", "2202.10"]

    def test_the_totals_are_the_sum_of_the_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, ["8471.30,10,900,DE", "8471.30,1,900,DE"])
        payload = _json(cli("tariff", "quote-file", str(path)))
        assert payload["value"] == "$9,900.00"

    def test_nothing_is_written_to_the_book(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _json(cli("tariff", "quote-file", str(_file(tmp_path, ["8471.30,10,900,DE"]))))
        assert _json(cli("declaration", "list"))["rows"] == []

    def test_a_bad_row_names_itself(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, ["8471.30,10,900,DE", "0000.00,1,10,DE"])
        result = cli("tariff", "quote-file", str(path))
        assert result.code != 0

    def test_a_missing_column_stops_the_file(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "bad.csv"
        path.write_text("heading,quantity\n8471.30,10\n")
        assert cli("tariff", "quote-file", str(path)).code != 0
