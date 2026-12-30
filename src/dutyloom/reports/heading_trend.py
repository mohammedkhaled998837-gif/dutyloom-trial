"""One tariff heading, month by month.

The duty-by-heading report says which headings carry the book and the duty-by-month report says
how the book moved. Neither answers the question a client asks about one product: is this
heading growing, is it seasonal, and did the rate change move it. A broker who has just been
asked to quote a year of laptops needs the last twelve months of that heading, not of
everything.

Each month reads the same rule as the duty-by-heading report - final assessments only, voided
declarations excluded - so the twelve rows add up to the single row the other report would give
for the same window.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import duty_by_heading
from dutyloom.reports.month_close import MonthWindow

DEFAULT_MONTHS = 12


@dataclass(frozen=True)
class HeadingMonth:
    """One month of one heading."""

    month: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money

    @property
    def effective_rate_bp(self) -> int:
        """Duty as basis points of the value that carried it.

        This is the number that shows a rate change rather than a volume change: a month with
        twice the value and the same rate is twice the duty, and the rate says which happened.
        """
        if self.customs_value.cents == 0:
            return 0
        return self.duty.cents * 10_000 // self.customs_value.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "declarations": self.declarations,
            "lines": self.lines,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "effective_rate_bp": self.effective_rate_bp,
        }


@dataclass(frozen=True)
class HeadingTrendReport:
    """The heading's months, oldest first, with the totals behind them."""

    heading: str
    description: str
    months: tuple[HeadingMonth, ...]

    @property
    def duty(self) -> Money:
        return Money(sum(month.duty.cents for month in self.months))

    @property
    def customs_value(self) -> Money:
        return Money(sum(month.customs_value.cents for month in self.months))

    @property
    def busiest_month(self) -> str | None:
        """The month that carried the most duty, or None when nothing was assessed."""
        if not self.months:
            return None
        best = max(self.months, key=lambda month: (month.duty.cents, month.month))
        return best.month if best.duty.cents else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading,
            "description": self.description,
            "months": len(self.months),
            "duty": self.duty.format(symbol="$"),
            "customs_value": self.customs_value.format(symbol="$"),
            "busiest_month": self.busiest_month,
            "rows": [month.to_dict() for month in self.months],
        }


def shift(window: MonthWindow, back: int) -> MonthWindow:
    """The month ``back`` months before ``window``, crossing years without arithmetic slips."""
    index = (window.year * 12 + (window.month - 1)) - back
    return MonthWindow(year=index // 12, month=index % 12 + 1, tz=window.tz)


def build(
    repos: Repos,
    heading_code: str,
    window: MonthWindow,
    *,
    months: int = DEFAULT_MONTHS,
) -> HeadingTrendReport:
    """The last ``months`` months of one heading, ending with ``window``, oldest first.

    A heading with no assessments in a month still gets a row of zeroes: the gap is the point,
    and a month missing from the list would read as a month the report did not look at. The
    heading itself must exist, because a typo that returns twelve empty months is worse than an
    error.
    """
    heading = repos.tariff.require_by_code(heading_code)
    rows: list[HeadingMonth] = []
    for back in range(max(0, months) - 1, -1, -1):
        target = shift(window, back)
        totals = duty_by_heading.build(repos, since=target.starts_at, until=target.ends_at, limit=None).rows
        match = next((row for row in totals if row.heading_code == heading.code), None)
        rows.append(
            HeadingMonth(
                month=target.label,
                declarations=match.declarations if match else 0,
                lines=match.lines if match else 0,
                customs_value=match.customs_value if match else Money.zero(),
                duty=match.duty if match else Money.zero(),
                tax=match.tax if match else Money.zero(),
            )
        )
    return HeadingTrendReport(heading=heading.code, description=heading.description, months=tuple(rows))


def current_window(today: date) -> MonthWindow:
    """The month a date falls in, for a caller that has no month in mind."""
    return MonthWindow(year=today.year, month=today.month)


__all__ = [
    "DEFAULT_MONTHS",
    "HeadingMonth",
    "HeadingTrendReport",
    "build",
    "current_window",
    "shift",
]
