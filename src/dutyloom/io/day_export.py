"""``dutyloom data export-day``: the day book as a file the desk can keep.

The report answers on screen; the file is what goes to whoever signs the cash-up. It is one row per
trader - the same fold the report prints - plus a total row, because a spreadsheet that has to add up
its own rows is a spreadsheet somebody gets wrong at eleven at night.

The export reads the same `day_book` module the report reads, so the file and the screen cannot
disagree: there is one fold, and two ways of showing it.
"""

from __future__ import annotations

from pathlib import Path

from dutyloom.domain.context import Repos
from dutyloom.io.csv_io import write_rows
from dutyloom.io.export import ExportResult
from dutyloom.money import Money
from dutyloom.periods import DayWindow
from dutyloom.reports import day_book

COLUMNS = (
    "day",
    "trader",
    "lodged",
    "assessed",
    "amendments",
    "voids",
    "collected",
    "refunded",
    "written_off",
    "outstanding",
)


def export_range(
    repos: Repos,
    path: Path,
    window: DayWindow,
    days: int,
    *,
    force: bool = False,
) -> ExportResult:
    """Write a run of days, one row per day, with the run's total on the end.

    The week's file is the same shape as the day's, because the desk keeps them in the same folder: a
    row per day, then the total, so the sheet can be read either way without a second header.
    """
    run = day_book.build_range(repos, window, days)
    rows = [
        {
            "day": day.window.label,
            "trader": "ALL",
            "lodged": day.lodged.count,
            "assessed": day.assessed.total.format(symbol="$"),
            "amendments": day.line("amendments").total.format(symbol="$"),
            "voids": day.line("voids").total.format(symbol="$"),
            "collected": day.collected.total.format(symbol="$"),
            "refunded": day.refunded.total.format(symbol="$"),
            "written_off": day.written_off.total.format(symbol="$"),
            "outstanding": day.outstanding.total.format(symbol="$"),
        }
        for day in run.rows
    ]
    total = run.total()
    rows.append(
        {
            "day": f"{run.rows[0].window.label}..{window.label}",
            "trader": "TOTAL",
            "lodged": total.lodged.count,
            "assessed": total.assessed.total.format(symbol="$"),
            "amendments": total.line("amendments").total.format(symbol="$"),
            "voids": total.line("voids").total.format(symbol="$"),
            "collected": total.collected.total.format(symbol="$"),
            "refunded": total.refunded.total.format(symbol="$"),
            "written_off": total.written_off.total.format(symbol="$"),
            "outstanding": total.outstanding.total.format(symbol="$"),
        }
    )
    written = write_rows(path, columns=COLUMNS, rows=rows, force=force)
    return ExportResult(path=path, rows=written)


def export_day(
    repos: Repos,
    path: Path,
    window: DayWindow,
    *,
    force: bool = False,
) -> ExportResult:
    """Write the day book, one row per trader and a total row, and say how many rows landed."""
    matrix = day_book.build_by_trader(repos, window)
    rows = [
        {
            "day": window.label,
            "trader": row.trader,
            "lodged": row.lodged.count,
            "assessed": row.assessed.total.format(symbol="$"),
            "amendments": row.line("amendments").total.format(symbol="$"),
            "voids": row.line("voids").total.format(symbol="$"),
            "collected": row.collected.total.format(symbol="$"),
            "refunded": row.refunded.total.format(symbol="$"),
            "written_off": row.written_off.total.format(symbol="$"),
            "outstanding": row.outstanding.total.format(symbol="$"),
        }
        for row in matrix.rows
    ]
    rows.append(
        {
            "day": window.label,
            "trader": "TOTAL",
            "lodged": sum(row.lodged.count for row in matrix.rows),
            "assessed": _total([row.assessed.total for row in matrix.rows]),
            "amendments": _total([row.line("amendments").total for row in matrix.rows]),
            "voids": _total([row.line("voids").total for row in matrix.rows]),
            "collected": _total([row.collected.total for row in matrix.rows]),
            "refunded": _total([row.refunded.total for row in matrix.rows]),
            "written_off": _total([row.written_off.total for row in matrix.rows]),
            "outstanding": _total([row.outstanding.total for row in matrix.rows]),
        }
    )
    written = write_rows(path, columns=COLUMNS, rows=rows, force=force)
    return ExportResult(path=path, rows=written)


def _total(amounts: list[Money]) -> str:
    return Money(sum(amount.cents for amount in amounts)).format(symbol="$")
