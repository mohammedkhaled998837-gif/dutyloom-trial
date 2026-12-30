"""Payment plans: what is still owed on each, and which instalments are late.

A plan is a promise with dates in it. The ledger's outstanding balance cannot see the
difference between a trader who is on schedule and one who has missed two instalments and
is hoping nobody notices, because both owe the same money today. This report reads the
instalments, so the late ones are counted as late, with the days behind and the money they
carry - which is the number a broker needs before deciding whether to call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import interest_for
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.plans import PaymentPlan


@dataclass(frozen=True)
class PlanLine:
    """One plan that still has money owing."""

    plan: str
    declaration: str
    trader: str
    total: Money
    paid: Money
    outstanding: Money
    instalments: int
    overdue_count: int
    overdue_amount: Money
    days_overdue: int
    next_due: date | None
    interest: Money = field(default_factory=Money.zero)

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan": self.plan,
            "declaration": self.declaration,
            "trader": self.trader,
            "total": self.total.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "instalments": self.instalments,
            "overdue_count": self.overdue_count,
            "overdue_amount": self.overdue_amount.format(symbol="$"),
            "days_overdue": self.days_overdue,
            "next_due": self.next_due.isoformat() if self.next_due else None,
            "interest": self.interest.format(symbol="$"),
        }


@dataclass(frozen=True)
class TraderPlans:
    """One trader's plans, added up."""

    trader: str
    plans: int
    outstanding: Money
    overdue_plans: int
    overdue_amount: Money
    worst_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "plans": self.plans,
            "outstanding": self.outstanding.format(symbol="$"),
            "overdue_plans": self.overdue_plans,
            "overdue_amount": self.overdue_amount.format(symbol="$"),
            "worst_days": self.worst_days,
        }


@dataclass(frozen=True)
class PlanReport:
    """The plans, the latest first, with the totals a collector needs."""

    lines: tuple[PlanLine, ...]
    as_of: datetime

    @property
    def plans(self) -> int:
        return len(self.lines)

    @property
    def outstanding(self) -> Money:
        return Money(sum(line.outstanding.cents for line in self.lines))

    @property
    def overdue_plans(self) -> int:
        return sum(1 for line in self.lines if line.overdue_count > 0)

    @property
    def interest(self) -> Money:
        """Interest the late instalments have run up, at the configured rate."""
        return Money(sum(line.interest.cents for line in self.lines))

    @property
    def overdue_amount(self) -> Money:
        return Money(sum(line.overdue_amount.cents for line in self.lines))

    @property
    def by_trader(self) -> tuple[TraderPlans, ...]:
        """The plans folded per trader, the one furthest behind first.

        A trader with three plans is not three calls, it is one conversation about whether the
        arrangement is working, so the fold carries the worst lateness rather than an average:
        an average would let one plan sixty days late hide behind two that are on time.
        """
        grouped: dict[str, list[PlanLine]] = {}
        for line in self.lines:
            grouped.setdefault(line.trader, []).append(line)
        rows = [
            TraderPlans(
                trader=trader,
                plans=len(members),
                outstanding=Money(sum(member.outstanding.cents for member in members)),
                overdue_plans=sum(1 for member in members if member.overdue_count > 0),
                overdue_amount=Money(sum(member.overdue_amount.cents for member in members)),
                worst_days=max((member.days_overdue for member in members), default=0),
            )
            for trader, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-row.worst_days, -row.overdue_amount.cents, row.trader))
        return tuple(rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "plans": self.plans,
            "outstanding": self.outstanding.format(symbol="$"),
            "overdue_plans": self.overdue_plans,
            "overdue_amount": self.overdue_amount.format(symbol="$"),
            "interest": self.interest.format(symbol="$"),
            "rows": [line.to_dict() for line in self.lines],
            "traders": [row.to_dict() for row in self.by_trader],
        }


def build(repos: Repos, *, trader_id: str | None = None, overdue_only: bool = False) -> PlanReport:
    """Every open plan with money still owing, the most overdue first.

    A plan with nothing left to pay is finished and stays out, even before it is closed -
    the outstanding figure is what the report is about. ``trader_id`` filters after the
    read, because a plan knows its assessment rather than its trader.
    """
    now = repos.session.clock.now()
    today = day_of(now, repos.session.timezone)
    lines: list[PlanLine] = []
    for plan in repos.plans.all_open():
        if plan.outstanding.cents == 0:
            continue
        assessment = repos.assessments.get(plan.assessment_id)
        declaration = repos.declarations.get(assessment.declaration_id)
        if trader_id is not None and declaration.trader_id != trader_id:
            continue
        line = _line_for(repos, plan, declaration, today)
        if overdue_only and line.overdue_count == 0:
            continue
        lines.append(line)
    lines.sort(key=lambda row: (-row.days_overdue, -row.outstanding.cents, row.plan))
    return PlanReport(lines=tuple(lines), as_of=now)


def _line_for(repos: Repos, plan: PaymentPlan, declaration: Declaration, today: date) -> PlanLine:
    trader = repos.traders.get(declaration.trader_id)
    overdue = plan.overdue(today)
    overdue_amount = Money(sum(instalment.outstanding.cents for instalment in overdue))
    days_overdue = max(((today - instalment.due_on).days for instalment in overdue), default=0)
    next_instalment = plan.next_due()
    return PlanLine(
        plan=plan.id,
        declaration=declaration.number,
        trader=trader.code,
        total=plan.total,
        paid=plan.paid,
        outstanding=plan.outstanding,
        instalments=len(plan.instalments),
        overdue_count=len(overdue),
        overdue_amount=overdue_amount,
        days_overdue=days_overdue,
        next_due=next_instalment.due_on if next_instalment is not None else None,
        interest=(
            interest_for(repos, _assessment_of(repos, plan), due_on=overdue[0].due_on, as_of=today)
            if overdue
            else Money.zero()
        ),
    )


def _assessment_of(repos: Repos, plan: PaymentPlan) -> Any:
    """The assessment a plan pays for; every plan has exactly one."""
    return repos.assessments.get(plan.assessment_id)


__all__ = ["PlanLine", "PlanReport", "TraderPlans", "build"]
