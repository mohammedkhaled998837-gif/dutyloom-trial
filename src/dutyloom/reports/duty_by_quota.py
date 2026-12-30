"""Duty cleared under each tariff quota, and what that cost the ceiling.

A quota is a ceiling on a reduced rate, so the duty under it is the money the rate
saved and the quantity beside it is what that saving cost in room. Read together
they answer the question a broker is asked at the end of a period: which quota is
earning its ceiling, and which is being spent on goods that would have cleared at
the same rate anyway.

Lines that claimed no quota are left out: they are the heading's ordinary rate and
belong in the heading report, not in a list of quotas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.quantity import Quantity


@dataclass(frozen=True)
class QuotaLine:
    """One quota's contribution over the reporting window."""

    quota_id: str
    heading_code: str
    declarations: int
    lines: int
    quantity: Quantity
    customs_value: Money
    duty: Money
    tax: Money

    @property
    def duty_per_unit(self) -> Money:
        """Duty carried per unit of the ceiling, which is what compares one quota to another."""
        if self.quantity.milli <= 0:
            return Money.zero()
        return Money(round(self.duty.cents * 1000 / self.quantity.milli))

    def to_dict(self) -> dict[str, Any]:
        return {
            "quota_id": self.quota_id,
            "heading": self.heading_code,
            "declarations": self.declarations,
            "lines": self.lines,
            "quantity": self.quantity.format(),
            "duty_per_unit": self.duty_per_unit.format(symbol="$"),
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
        }


@dataclass(frozen=True)
class DutyByQuotaReport:
    """Every quota that carried duty in the window, largest duty first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[QuotaLine, ...]

    @property
    def duty_total(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.duty
        return running

    @property
    def quantity_total(self) -> Quantity:
        running = Quantity.zero()
        for row in self.rows:
            running = Quantity(running.milli + row.quantity.milli)
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "quotas": len(self.rows),
            "quantity_total": self.quantity_total.format(),
            "duty_total": self.duty_total.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None, limit: int | None = None
) -> DutyByQuotaReport:
    rows = tuple(
        QuotaLine(
            quota_id=row.quota_id,
            heading_code=row.heading_code,
            declarations=row.declarations,
            lines=row.lines,
            quantity=Quantity(row.quantity_milli),
            customs_value=row.customs_value,
            duty=row.duty,
            tax=row.tax,
        )
        for row in repos.assessments.quota_totals(since=since, until=until, limit=limit)
    )
    return DutyByQuotaReport(since=since, until=until, rows=rows)


__all__ = ["DutyByQuotaReport", "QuotaLine", "build"]
