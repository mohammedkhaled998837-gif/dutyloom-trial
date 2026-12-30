"""Charged, collected and outstanding, month by month, for the whole book.

The month-close report answers one month at a time and the trial balance answers a period
with the position behind it. Neither shows the shape of a year: whether the duty being
charged is growing, whether the collecting is keeping up with it, and which months left
something behind.

Each row is read from the same rules as every other report - the charge is the assessment
total, the collection is the payments that stayed, the outstanding is the balance rule - so
a month here cannot disagree with its own close.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.periods import require_trend_months
from dutyloom.reports.month_close import MonthWindow


@dataclass(frozen=True)
class DutyMonth:
    """One month of charging and collecting."""

    window: MonthWindow
    assessed: Money
    collected: Money
    outstanding: Money
    declarations: int

    @property
    def collected_share(self) -> int:
        """Basis points of the month's charge that came in during the same month."""
        if self.assessed.cents == 0:
            return 0
        return min(10_000, round(self.collected.cents * 10_000 / self.assessed.cents))

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "assessed": self.assessed.format(symbol="$"),
                "collected": self.collected.format(symbol="$"),
                "outstanding": self.outstanding.format(symbol="$"),
                "declarations": self.declarations,
                "collected_share": f"{self.collected_share / 100:.1f}%",
            }
        )
        return payload


@dataclass(frozen=True)
class DutyTrend:
    """The months, oldest first, with the totals behind them."""

    months: tuple[DutyMonth, ...]

    @property
    def total_assessed(self) -> Money:
        return Money(sum(month.assessed.cents for month in self.months))

    @property
    def total_collected(self) -> Money:
        return Money(sum(month.collected.cents for month in self.months))

    def to_dict(self) -> dict[str, Any]:
        return {
            "months": len(self.months),
            "total_assessed": self.total_assessed.format(symbol="$"),
            "total_collected": self.total_collected.format(symbol="$"),
        }


def _shift(window: MonthWindow, back: int) -> MonthWindow:
    index = (window.year * 12 + (window.month - 1)) - back
    return MonthWindow(year=index // 12, month=index % 12 + 1, tz=window.tz)


def _month(repos: Repos, window: MonthWindow, trader_id: str | None) -> DutyMonth:
    assessments = repos.assessments.finalised_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id
    )
    payments = repos.billing.payments_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id
    )
    outstanding = Money.zero()
    balances = repos.assessments.balances_before(window.ends_at, trader_id)
    for assessment in assessments:
        due = balances.get(assessment.id, Money.zero())
        outstanding = Money(outstanding.cents + due.cents)
    return DutyMonth(
        window=window,
        assessed=Money(sum(assessment.total.cents for assessment in assessments)),
        collected=Money(sum(payment.amount.cents for payment in payments)),
        outstanding=outstanding,
        declarations=len(assessments),
    )


def build(
    repos: Repos,
    window: MonthWindow,
    *,
    months: int = 12,
    trader_id: str | None = None,
) -> DutyTrend:
    """The last ``months`` months ending with ``window``, oldest first."""
    require_trend_months(months)
    windows = [_shift(window, back) for back in range(months - 1, -1, -1)]
    return DutyTrend(months=tuple(_month(repos, item, trader_id) for item in windows))


def current_window(today: date) -> MonthWindow:
    return MonthWindow(year=today.year, month=today.month)


__all__ = ["DutyMonth", "DutyTrend", "build", "current_window"]
