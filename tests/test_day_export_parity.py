"""The file the desk exports is the day book it read on screen, plus a total row.

An export that is computed separately is a second opinion about the same day, and the desk would find
out at the audit. The file is written from the same fold, so the rows have to match the report's rows
figure for figure, and the total row has to be the sum of them.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def _read(path: Path) -> list[dict[str, str]]:
    import csv

    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_the_export_matches_the_report(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    target = tmp_path / "day.csv"
    exported = cli("data", "export-day", str(target), "--day", "2026-03-02")
    assert exported.code == 0, exported.text
    folded = cli("report", "day", "--day", "2026-03-02", "--by-trader")
    assert folded.payload is not None
    rows = _read(target)
    assert len(rows) == len(folded.payload["rows"]) + 1
    first = rows[0]
    report_row = folded.payload["rows"][0]
    assert first["trader"] == report_row["trader"]
    for key in ("assessed", "collected", "outstanding"):
        assert _cents(first[key]) == _cents(report_row[key]["total"]), key


def test_the_total_row_is_the_sum_of_the_rows(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    target = tmp_path / "day.csv"
    assert cli("data", "export-day", str(target), "--day", "2026-03-02").code == 0
    rows = _read(target)
    total = rows[-1]
    assert total["trader"] == "TOTAL"
    for key in ("assessed", "collected", "outstanding"):
        assert _cents(total[key]) == sum(_cents(row[key]) for row in rows[:-1]), key


def test_the_export_carries_the_day_it_is_about(
    pinned: FixedClock, seeded: dict[str, str], tmp_path: Path, cli: Callable[..., CliResult]
) -> None:
    target = tmp_path / "quiet.csv"
    exported = cli("data", "export-day", str(target), "--day", "2026-01-05")
    assert exported.code == 0, exported.text
    assert exported.payload is not None
    assert exported.payload["day"] == "2026-01-05"
    rows = _read(target)
    assert {row["day"] for row in rows} == {"2026-01-05"}
