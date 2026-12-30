"""Duty and value grouped by tariff heading.

Only current assessments count: a superseded version is history, and adding it to
the totals would double-charge every amended declaration. This is the report a
broker sends to a client who asks where the duty went.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money


@dataclass(frozen=True)
class HeadingTotal:
    """One heading's contribution over the reporting window."""

    heading_code: str
    description: str
    declarations: int
    lines: int
    customs_value: Money
    duty: Money
    tax: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading_code,
            "description": self.description,
            "declarations": self.declarations,
            "lines": self.lines,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
        }


@dataclass(frozen=True)
class DutyByHeadingReport:
    """Every heading in the window, largest duty first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[HeadingTotal, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "duty_total": self.duty_total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None, limit: int | None = None
) -> DutyByHeadingReport:
    totals = tuple(
        HeadingTotal(
            heading_code=row.heading_code,
            description=row.description,
            declarations=row.declarations,
            lines=row.lines,
            customs_value=row.customs_value,
            duty=row.duty,
            tax=row.tax,
        )
        for row in repos.assessments.heading_totals(since=since, until=until, limit=limit)
    )
    return DutyByHeadingReport(since=since, until=until, rows=totals)
