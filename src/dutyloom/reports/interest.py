"""Late interest accrued inside one month, declaration by declaration.

A balance that has been late since March did not cost the same in every month since: the
charge grows with the days, and a broker writing off a bad quarter needs to know which months
actually carried it. This report takes the interest at the end of the month and subtracts the
interest at its start, so the difference is what that month added.

The balance and decisions are those in force at the end of the requested window.
Both endpoints use that same principal so the difference measures elapsed days.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import interest_for
from dutyloom.money import Money
from dutyloom.reports.month_close import MonthWindow

BASIS = "balance_at_close"


@dataclass(frozen=True)
class InterestLine:
    """One unpaid declaration and what the month added to its interest."""

    declaration: str
    trader: str
    outstanding: Money
    interest_in_month: Money
    interest_to_date: Money
    waived: bool
    disputed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "outstanding": self.outstanding.format(symbol="$"),
            "interest_in_month": self.interest_in_month.format(symbol="$"),
            "interest_to_date": self.interest_to_date.format(symbol="$"),
            "waived": self.waived,
            "disputed": self.disputed,
        }


@dataclass(frozen=True)
class CustomerInterest:
    """One trader's share of the month's interest."""

    trader: str
    declarations: int
    outstanding: Money
    interest_in_month: Money
    interest_to_date: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "declarations": self.declarations,
            "outstanding": self.outstanding.format(symbol="$"),
            "interest_in_month": self.interest_in_month.format(symbol="$"),
            "interest_to_date": self.interest_to_date.format(symbol="$"),
        }


@dataclass(frozen=True)
class InterestReport:
    """One month of interest, the biggest addition first."""

    window: MonthWindow
    lines: tuple[InterestLine, ...]
    as_of: datetime
    basis: str = BASIS

    @property
    def by_customer(self) -> tuple[CustomerInterest, ...]:
        """The same money, added up per trader, biggest addition first.

        The per-declaration list answers "which file", this answers "who to call": a trader
        with ten small late files and a trader with one large one look identical in the total
        and completely different on the phone.
        """
        grouped: dict[str, list[InterestLine]] = {}
        for line in self.lines:
            grouped.setdefault(line.trader, []).append(line)
        rows = [
            CustomerInterest(
                trader=trader,
                declarations=len(members),
                outstanding=Money(sum(member.outstanding.cents for member in members)),
                interest_in_month=Money(sum(member.interest_in_month.cents for member in members)),
                interest_to_date=Money(sum(member.interest_to_date.cents for member in members)),
            )
            for trader, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-row.interest_in_month.cents, row.trader))
        return tuple(rows)

    @property
    def accrued(self) -> Money:
        return Money(sum(line.interest_in_month.cents for line in self.lines))

    @property
    def to_date(self) -> Money:
        return Money(sum(line.interest_to_date.cents for line in self.lines))

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.window.label,
            "starts_at": self.window.starts_at.isoformat(),
            "ends_at": self.window.ends_at.isoformat(),
            "as_of": self.as_of.isoformat(),
            "basis": self.basis,
            "count": len(self.lines),
            "accrued": self.accrued.format(symbol="$"),
            "to_date": self.to_date.format(symbol="$"),
            "rows": [line.to_dict() for line in self.lines],
            "customers": [row.to_dict() for row in self.by_customer],
        }


def month_days(window: MonthWindow, today: date) -> tuple[date, date]:
    """The part of the month that has actually happened, for a month still running."""
    start = day_of(window.starts_at, window.tz)
    last = day_of(window.ends_at, window.tz) - timedelta(days=1)
    end = min(last, today)
    return start, end


def build(
    repos: Repos,
    window: MonthWindow,
    *,
    trader_id: str | None = None,
    respect_waiver: bool = True,
) -> InterestReport:
    """What the month added to each unpaid balance, largest addition first.

    A waiver or an open dispute answers zero through the ledger rule, so a balance somebody
    has already decided not to charge is listed with nothing accrued and a flag saying why -
    the row stays visible, because a report that silently dropped it would make the decision
    look like a missing declaration.
    """
    now = repos.session.clock.now()
    today = day_of(now, repos.session.timezone)
    start, end = month_days(window, today)
    if end < start:
        return InterestReport(window=window, lines=(), as_of=now)
    cutoff = min(window.ends_at, repos.session.tomorrow())
    lines = lines_before(repos, trader_id, cutoff, start, end, respect_waiver=respect_waiver)
    return InterestReport(window=window, lines=lines, as_of=now)


def lines_before(
    repos: Repos,
    trader_id: str | None,
    cutoff: datetime,
    start: date,
    end: date,
    *,
    respect_waiver: bool = True,
) -> tuple[InterestLine, ...]:
    """For both the month and a statement, exclude later payments and decisions."""
    waived = {
        row.assessment_id
        for row in repos.waivers.all_waivers()
        if row.waived_at < cutoff
        and (row.revoked_at is None or row.revoked_at >= cutoff)
        and (row.expires_on is None or row.expires_on >= end)
    }
    disputed = {
        row.assessment_id
        for row in repos.disputes.all()
        if row.opened_at < cutoff and (row.resolved_at is None or row.resolved_at >= cutoff)
    }
    lines: list[InterestLine] = []
    for aid, outstanding in repos.assessments.balances_before(cutoff, trader_id).items():
        if outstanding.cents == 0:
            continue
        assessment = repos.assessments.get(aid)
        declaration = repos.declarations.get(assessment.declaration_id)
        lodged = min(declaration.lodged_at or assessment.created_at, assessment.created_at)
        due_on = day_of(lodged, repos.session.timezone)
        at_end = at_start = Money.zero()
        if not respect_waiver or (aid not in waived and aid not in disputed):
            at_end = interest_for(
                repos, assessment, due_on=due_on, as_of=end, respect_waiver=False, outstanding=outstanding
            )
            at_start = interest_for(
                repos,
                assessment,
                due_on=due_on,
                as_of=start - timedelta(days=1),
                respect_waiver=False,
                outstanding=outstanding,
            )
        in_month = Money(max(0, at_end.cents - at_start.cents))
        lines.append(
            InterestLine(
                declaration=declaration.number,
                trader=repos.traders.get(declaration.trader_id).code,
                outstanding=outstanding,
                interest_in_month=in_month,
                interest_to_date=at_end,
                waived=aid in waived,
                disputed=aid in disputed,
            )
        )
    lines.sort(key=lambda line: (-line.interest_in_month.cents, line.declaration))
    return tuple(lines)
