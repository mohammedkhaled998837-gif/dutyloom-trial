"""A week read per trader and a week written to a file are the same week, day for day.

The desk reads the fold when it wants to know who did the business, and the file when it wants to send
the week somewhere. Both are built from `build_range`, so the fold's totals are the run's totals and the
file's rows are the run's days.
"""

from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path

from dutyloom.clock import FixedClock
from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: str) -> int:
    return round(float(text.replace("$", "").replace(",", "")) * 100)


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_the_fold_totals_the_run(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    week = cli("report", "week", "--days", "7", "--ending", "2026-03-02")
    folded = cli("report", "week", "--days", "7", "--ending", "2026-03-02", "--by-trader")
    assert week.code == 0
    assert folded.code == 0
    assert week.payload is not None
    assert folded.payload is not None
    assert folded.payload["days"] == 7
    row = folded.payload["rows"][0]
    for key in ("assessed", "collected", "outstanding"):
        assert _cents(row[key]["total"]) == _cents(week.payload["total"][key]["total"]), key


def test_the_fold_leaves_out_a_quiet_account(
    pinned: FixedClock, seeded: dict[str, str], lodged: dict[str, str], cli: Callable[..., CliResult]
) -> None:
    made = cli("trader", "add", "--code", "QUIETCO", "--name", "Quiet Co")
    assert made.code == 0, made.text
    folded = cli("report", "week", "--days", "3", "--ending", "2026-03-02", "--by-trader")
    assert folded.payload is not None
    assert [row["trader"] for row in folded.payload["rows"]] == ["ACME"]


def test_the_week_file_is_the_week_report(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    target = tmp_path / "week.csv"
    exported = cli("data", "export-week", str(target), "--days", "3", "--ending", "2026-03-02")
    assert exported.code == 0, exported.text
    week = cli("report", "week", "--days", "3", "--ending", "2026-03-02")
    assert week.payload is not None
    rows = _read(target)
    assert len(rows) == 3 + 1
    assert [row["day"] for row in rows[:-1]] == [row["day"] for row in week.payload["rows"]]
    for row, day in zip(rows[:-1], week.payload["rows"], strict=True):
        assert _cents(row["collected"]) == _cents(day["collected"]["total"])
        assert _cents(row["outstanding"]) == _cents(day["outstanding"]["total"])


def test_the_week_file_ends_on_the_runs_total(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    make: Factories,
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    make.payment(amount="250.00", allocate=True)
    target = tmp_path / "week.csv"
    assert cli("data", "export-week", str(target), "--days", "3", "--ending", "2026-03-02").code == 0
    rows = _read(target)
    total = rows[-1]
    assert total["trader"] == "TOTAL"
    assert total["day"].endswith("2026-03-02")
    for key in ("assessed", "collected", "outstanding"):
        assert _cents(total[key]) == sum(_cents(row[key]) for row in rows[:-1]), key
