"""Duty, tax and fees by month, for the period a finance team asks about."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.clock import month_key
from dutyloom.domain.context import Repos
from dutyloom.domain.trader_statement import account_entries, charge_changes
from dutyloom.money import Money
from dutyloom.reports import trial_balance
from dutyloom.reports.month_close import MonthWindow
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class MonthRevenue:
    """One month of assessed money."""

    month: str
    declarations: int
    customs_value: Money
    duty: Money
    tax: Money
    fees: Money
    book: trial_balance.TrialBalance

    @property
    def total(self) -> Money:
        # What the month charged: the value of the goods is reported beside it, not
        # added to it.
        return (
            self.book.movement("charges").total
            + self.book.movement("amendments").total
            - self.book.movement("voids").total
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.book.figures(),
            "assessed": self.book.figures()["charges"],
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
    """Net components of the same dated changes as the trial balance."""
    tz = repos.session.timezone
    stop = repos.session.tomorrow()
    parts: dict[str, list[int]] = {}
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for at, _, _, _ in account_entries(repos, trader.id, until=stop):
            parts.setdefault(month_key(at, tz), [0] * 4)
        for at, _, _, old, new in charge_changes(repos, trader.id, stop):
            amounts = parts[month_key(at, tz)]
            for version, sign in ((old, -1), (new, 1)):
                if version:
                    for i, value in enumerate(
                        (version.customs_value, version.duty, version.tax, version.fees)
                    ):
                        amounts[i] += sign * value.cents
    rows = []
    for label in sorted(parts, reverse=True)[:limit]:
        window = MonthWindow.parse(label, tz=tz)
        book = trial_balance.build(repos, since=window.starts_at, until=window.ends_at)
        value, duty, tax, fees = parts[label]
        rows.append(
            MonthRevenue(
                label,
                book.movement("charges").count,
                Money(value),
                Money(duty),
                Money(tax),
                Money(fees),
                book,
            )
        )
    return RevenueReport(rows=tuple(rows))
