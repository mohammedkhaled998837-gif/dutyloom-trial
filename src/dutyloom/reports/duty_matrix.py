"""Duty by heading and month, as a matrix.

The heading report says what is expensive and the month report says when the work happened;
neither answers the question a broker asks before quoting a client: is this heading growing,
and did the growth happen this month or last. The matrix answers it by crossing the two, with
each heading's row carrying its own trend so a reader does not have to compare two reports by
eye.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import duty_by_heading
from dutyloom.reports.month_close import MonthWindow

DEFAULT_MONTHS = 6
DEFAULT_HEADINGS = 12


@dataclass(frozen=True)
class MatrixRow:
    """One heading, its months, and where it is going."""

    heading: str
    description: str
    months: tuple[Money, ...]

    @property
    def total(self) -> Money:
        return Money(sum(month.cents for month in self.months))

    @property
    def trend(self) -> str:
        """Up, down or flat: the last month against the one before it.

        A single month is compared against nothing, so a row with one month is flat by
        definition rather than a guess about a direction nobody can see yet.
        """
        if len(self.months) < 2:
            return "flat"
        latest, previous = self.months[-1].cents, self.months[-2].cents
        if latest > previous:
            return "up"
        if latest < previous:
            return "down"
        return "flat"

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading,
            "description": self.description,
            "months": [month.format(symbol="$") for month in self.months],
            "total": self.total.format(symbol="$"),
            "trend": self.trend,
        }


@dataclass(frozen=True)
class DutyMatrix:
    """The matrix, the month labels and the column totals."""

    labels: tuple[str, ...]
    rows: tuple[MatrixRow, ...]
    as_of: datetime

    def column_totals(self) -> tuple[Money, ...]:
        return tuple(
            Money(sum(row.months[index].cents for row in self.rows)) for index in range(len(self.labels))
        )

    @property
    def total(self) -> Money:
        return Money(sum(row.total.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "months": list(self.labels),
            "totals": [total.format(symbol="$") for total in self.column_totals()],
            "grand_total": self.total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def windows_ending(at: MonthWindow, months: int) -> list[MonthWindow]:
    """``months`` windows ending with ``at``, oldest first."""
    windows: list[MonthWindow] = []
    year, month = at.year, at.month
    for _ in range(max(1, months)):
        windows.append(MonthWindow(year, month, tz=at.tz))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return list(reversed(windows))


def build(
    repos: Repos,
    *,
    months: int = DEFAULT_MONTHS,
    headings: int = DEFAULT_HEADINGS,
    at: MonthWindow | None = None,
) -> DutyMatrix:
    """Duty per heading per month, the biggest heading first.

    The heading list is chosen by total duty across the whole window, so a heading that only
    appeared last month still makes the table if it mattered, and the months are read from
    the same ledger rule the single-month reports use.
    """
    now = repos.session.clock.now()
    end = at or MonthWindow(repos.today().year, repos.today().month, tz=repos.session.timezone)
    windows = windows_ending(end, months)
    totals: dict[str, list[int]] = {}
    descriptions: dict[str, str] = {}
    for window in windows:
        for row in duty_by_heading.build(
            repos, since=window.starts_at, until=window.ends_at, limit=None
        ).rows:
            bucket = totals.setdefault(row.heading_code, [0] * len(windows))
            bucket[windows.index(window)] += row.duty.cents
            if row.description:
                descriptions[row.heading_code] = row.description
    rows = [
        MatrixRow(
            heading=code,
            description=descriptions.get(code, ""),
            months=tuple(Money(cents) for cents in bucket),
        )
        for code, bucket in totals.items()
    ]
    rows.sort(key=lambda row: (-row.total.cents, row.heading))
    return DutyMatrix(
        labels=tuple(window.label for window in windows),
        rows=tuple(rows[: max(1, headings)]),
        as_of=now,
    )
