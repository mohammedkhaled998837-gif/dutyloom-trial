"""What the payment plans will collect, month by month.

A plan is a promise of dated instalments, and the money a broker can count on next month is the
sum of the instalments due in it. The cash report answers what came in; this one answers what is
scheduled to, which is the number a broker needs before agreeing to a plan that starts in three
weeks.

Overdue instalments are reported apart from the calendar. They were scheduled for months that
have already gone, and folding them into the current month would make this month look better than
it is and the past look settled.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money


@dataclass(frozen=True)
class CalendarMonth:
    """One month of scheduled instalments."""

    month: str
    instalments: int
    scheduled: Money
    paid: Money

    @property
    def outstanding(self) -> Money:
        return Money(max(0, self.scheduled.cents - self.paid.cents))

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "instalments": self.instalments,
            "scheduled": self.scheduled.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
        }


@dataclass(frozen=True)
class InstalmentCalendar:
    """The months ahead, plus what is already late."""

    as_of: date
    months: tuple[CalendarMonth, ...]
    overdue_instalments: int
    overdue: Money

    @property
    def scheduled_total(self) -> Money:
        running = Money.zero()
        for month in self.months:
            running = running + month.scheduled
        return running

    @property
    def outstanding_total(self) -> Money:
        running = Money.zero()
        for month in self.months:
            running = running + month.outstanding
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "months": len(self.months),
            "scheduled_total": self.scheduled_total.format(symbol="$"),
            "outstanding_total": self.outstanding_total.format(symbol="$"),
            "overdue_instalments": self.overdue_instalments,
            "overdue": self.overdue.format(symbol="$"),
            "rows": [month.to_dict() for month in self.months],
        }


def build(repos: Repos, *, months: int = 6) -> InstalmentCalendar:
    """The next few months of scheduled instalments, and what is already late."""
    if months < 1:
        raise ValueError("months must be at least 1")
    today = repos.today()
    horizon = _add_months(today, months)
    buckets: dict[str, list[tuple[Money, Money]]] = {}
    overdue_count = 0
    overdue_cents = 0
    for plan in repos.plans.all_open():
        for instalment in plan.instalments:
            if instalment.is_paid:
                continue
            if instalment.due_on < today:
                overdue_count += 1
                overdue_cents += instalment.outstanding.cents
                continue
            if instalment.due_on > horizon:
                continue
            key = instalment.due_on.strftime("%Y-%m")
            buckets.setdefault(key, []).append((instalment.amount, instalment.paid))
    rows = tuple(
        CalendarMonth(
            month=key,
            instalments=len(values),
            scheduled=Money(sum(amount.cents for amount, _paid in values)),
            paid=Money(sum(paid.cents for _amount, paid in values)),
        )
        for key, values in sorted(buckets.items())
    )
    return InstalmentCalendar(
        as_of=today,
        months=rows,
        overdue_instalments=overdue_count,
        overdue=Money(overdue_cents),
    )


def _add_months(day: date, months: int) -> date:
    """The same day some months on, clamped to the last day of a shorter month."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    for candidate in (day.day, 30, 29, 28):
        try:
            return date(year, month, min(candidate, day.day))
        except ValueError:
            continue
    return date(year, month, 28)


__all__ = ["CalendarMonth", "InstalmentCalendar", "build"]
