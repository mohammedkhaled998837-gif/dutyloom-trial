"""Duty, tax and fees by month, for the period a finance team asks about."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money


@dataclass(frozen=True)
class MonthRevenue:
    """One month of assessed money."""

    month: str
    declarations: int
    customs_value: Money
    duty: Money
    tax: Money
    fees: Money

    @property
    def total(self) -> Money:
        # What the month charged: the value of the goods is reported beside it, not
        # added to it.
        return self.duty + self.tax + self.fees

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "declarations": self.declarations,
            "customs_value": self.customs_value.format(symbol="$"),
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "fees": self.fees.format(symbol="$"),
            "total": self.total.format(symbol="$"),
        }


@dataclass(frozen=True)
class RevenueReport:
    """Revenue by month, newest first."""

    rows: tuple[MonthRevenue, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"rows": [row.to_dict() for row in self.rows]}


def build(repos: Repos, *, limit: int | None = None) -> RevenueReport:
    """Revenue by month, newest first, from the store's own count."""
    return RevenueReport(
        rows=tuple(
            MonthRevenue(
                month=totals.month,
                declarations=totals.declarations,
                customs_value=totals.customs_value,
                duty=totals.duty,
                tax=totals.tax,
                fees=totals.fees,
            )
            for totals in repos.assessments.monthly_totals(limit=limit)
        )
    )
