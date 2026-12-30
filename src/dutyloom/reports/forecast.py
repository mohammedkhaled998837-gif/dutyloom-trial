"""When the duty that is already owed is going to arrive.

A broker with thirty open declarations knows the total outstanding; what decides
whether next month is tight is the shape of that total over time. Instalments are
dated, so they belong in the week they fall due. Money owed on an assessment with
no plan has no date at all, and pretending otherwise would invent a schedule the
trader never agreed to - it is kept in its own undated line instead.

Weeks are calendar weeks anchored on the week containing the day the report is run,
so two runs on the same day produce the same buckets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import unpaid_layers
from dutyloom.money import Money

DEFAULT_WEEKS = 8


@dataclass(frozen=True)
class ForecastWeek:
    """Money falling due inside one week."""

    starts_on: date
    ends_on: date
    count: int
    due: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "starts_on": self.starts_on.isoformat(),
            "ends_on": self.ends_on.isoformat(),
            "count": self.count,
            "due": self.due.format(symbol="$"),
        }


@dataclass(frozen=True)
class Forecast:
    """The expected collection schedule, plus what has no schedule at all."""

    as_of: date
    weeks: tuple[ForecastWeek, ...]
    undated: Money
    undated_count: int
    beyond: Money

    @property
    def scheduled(self) -> Money:
        return Money(sum(week.due.cents for week in self.weeks))

    @property
    def total(self) -> Money:
        return Money(self.scheduled.cents + self.undated.cents + self.beyond.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "weeks": [week.to_dict() for week in self.weeks],
            "scheduled": self.scheduled.format(symbol="$"),
            "beyond": self.beyond.format(symbol="$"),
            "undated": self.undated.format(symbol="$"),
            "undated_count": self.undated_count,
            "total": self.total.format(symbol="$"),
        }


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def build(
    repos: Repos,
    *,
    now: datetime | None = None,
    weeks: int = DEFAULT_WEEKS,
    trader_id: str | None = None,
) -> Forecast:
    """Project the outstanding duty into weekly buckets from the current week."""
    moment = now or repos.session.clock.now()
    today = day_of(moment, repos.session.timezone)
    first = _week_start(today)
    horizon = first + timedelta(days=7 * weeks)
    due_by_week: dict[date, int] = {first + timedelta(days=7 * offset): 0 for offset in range(weeks)}
    counts = dict.fromkeys(due_by_week, 0)
    beyond = 0

    for plan in repos.plans.all_open(trader_id):
        for instalment in plan.instalments:
            owed = instalment.outstanding
            if owed.cents == 0:
                continue
            start = _week_start(instalment.due_on)
            if start in due_by_week:
                due_by_week[start] += owed.cents
                counts[start] += 1
            elif start >= horizon:
                beyond += owed.cents

    undated = 0
    undated_count = 0
    for assessment in repos.assessments.outstanding(trader_id):
        if repos.plans.find_for_assessment(assessment.id) is not None:
            continue
        owed = Money(sum(cents for _, cents in unpaid_layers(repos, assessment)))
        if owed.cents == 0:
            continue
        undated += owed.cents
        undated_count += 1

    buckets = tuple(
        ForecastWeek(
            starts_on=start,
            ends_on=start + timedelta(days=6),
            count=counts[start],
            due=Money(due_by_week[start]),
        )
        for start in sorted(due_by_week)
    )
    return Forecast(
        as_of=today,
        weeks=buckets,
        undated=Money(undated),
        undated_count=undated_count,
        beyond=Money(beyond),
    )
