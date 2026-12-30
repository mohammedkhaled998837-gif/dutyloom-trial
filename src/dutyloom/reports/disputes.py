"""Charges the client is arguing about, and how long the argument has run.

An open dispute is money nobody can act on: it cannot be written off, it should not be
chased, and the longer it stays open the more it looks like the broker is waiting for the
client to give up. The report exists so the age is visible, because the age is the only
part of a dispute that is nobody's decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from dutyloom.clock import day_of, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import interest_for
from dutyloom.money import Money


@dataclass(frozen=True)
class DisputeLine:
    """One open dispute, with the money at stake and how long it has run."""

    declaration: str
    trader: str
    amount: Money
    reason: str
    age_days: int
    opened_by: str
    frozen_interest: Money = field(default_factory=Money.zero)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "amount": self.amount.format(symbol="$"),
            "reason": self.reason,
            "age_days": self.age_days,
            "opened_by": self.opened_by,
            "frozen_interest": self.frozen_interest.format(symbol="$"),
        }


@dataclass(frozen=True)
class DisputeReport:
    """Every open dispute, the oldest first."""

    lines: tuple[DisputeLine, ...]
    as_of: datetime

    @property
    def at_stake(self) -> Money:
        return Money(sum(line.amount.cents for line in self.lines))

    @property
    def frozen_interest(self) -> Money:
        """The interest the open arguments are holding back while nobody can charge it."""
        return Money(sum(line.frozen_interest.cents for line in self.lines))

    @property
    def oldest_days(self) -> int:
        return max((line.age_days for line in self.lines), default=0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "open": len(self.lines),
            "at_stake": self.at_stake.format(symbol="$"),
            "oldest_days": self.oldest_days,
            "frozen_interest": self.frozen_interest.format(symbol="$"),
        }


def _frozen_interest(repos: Repos, assessment: Any, declaration: Any, now: datetime) -> Money:
    """What the wait would have cost if the argument were not open.

    The dispute itself answers zero everywhere else, so the only place this figure can be
    seen is here - and it is the number that says whether an argument has been worth having.
    """
    tz = repos.session.timezone
    due_on = day_of(declaration.lodged_at or declaration.created_at, tz)
    return interest_for(repos, assessment, due_on=due_on, as_of=day_of(now, tz), respect_waiver=False)


def build(repos: Repos) -> DisputeReport:
    """Every dispute still open, the oldest first."""
    now = repos.session.clock.now()
    lines: list[DisputeLine] = []
    for dispute in repos.disputes.all_open():
        assessment = repos.assessments.get(dispute.assessment_id)
        declaration = repos.declarations.get(assessment.declaration_id)
        trader = repos.traders.get(dispute.trader_id)
        lines.append(
            DisputeLine(
                declaration=declaration.number,
                trader=trader.code,
                amount=assessment.total,
                reason=dispute.reason,
                age_days=elapsed_days(dispute.opened_at, now, repos.session.timezone),
                opened_by=dispute.opened_by,
                frozen_interest=_frozen_interest(repos, assessment, declaration, now),
            )
        )
    lines.sort(key=lambda line: line.age_days, reverse=True)
    return DisputeReport(lines=tuple(lines), as_of=now)


__all__ = ["DisputeLine", "DisputeReport", "build"]
