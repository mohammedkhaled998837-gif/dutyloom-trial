"""Money the broker is holding and has not earned.

A payment arrives, an amendment shrinks the charge, and the difference stays on the
account until somebody refunds it or uses it. Nobody chases it, because nothing is
overdue: it is the broker's own liability, and the longer it sits the worse it looks to
the client who paid it.

The report ages it for that reason. A credit from last week is ordinary; a credit from
four months ago is money the broker should have returned, and the age is the only thing
that says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.common import text_of
from dutyloom.store.traders_repo import TraderFilter

BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("0-30", 0, 30),
    ("31-90", 31, 90),
    ("91-180", 91, 180),
    ("180+", 181, None),
)


def bucket_for(age_days: int) -> str:
    """The bucket label an age falls into."""
    for label, low, high in BUCKETS:
        if age_days >= low and (high is None or age_days <= high):
            return label
    return BUCKETS[-1][0]


@dataclass(frozen=True)
class CreditLine:
    """One trader's unclaimed money, and how long the oldest of it has been there."""

    trader: str
    name: str
    amount: Money
    payments: int
    oldest_days: int

    @property
    def bucket(self) -> str:
        return bucket_for(self.oldest_days)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "credit": self.amount.format(symbol="$"),
            "payments": self.payments,
            "oldest_days": self.oldest_days,
            "bucket": self.bucket,
        }


@dataclass(frozen=True)
class CreditReport:
    """Every trader holding money, oldest first."""

    lines: tuple[CreditLine, ...]
    as_of: datetime

    @property
    def total(self) -> Money:
        return Money(sum(line.amount.cents for line in self.lines))

    @property
    def buckets(self) -> dict[str, Money]:
        running = {label: Money.zero() for label, _, _ in BUCKETS}
        for line in self.lines:
            running[line.bucket] = Money(running[line.bucket].cents + line.amount.cents)
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "total_credit": self.total.format(symbol="$"),
            "traders": len(self.lines),
            "buckets": {label: amount.format(symbol="$") for label, amount in self.buckets.items()},
        }


def _line(repos: Repos, trader_id: str, now: datetime) -> CreditLine | None:
    amount = repos.billing.credit_balance(trader_id)
    if amount.cents <= 0:
        return None
    trader = repos.traders.get(trader_id)
    oldest = 0
    counted = 0
    for row in repos.billing.unapplied_all(trader_id=trader_id, reserve_claims=False):
        payment = repos.billing.get_payment(text_of(row, "payment_id"))
        counted += 1
        age = elapsed_days(payment.received_at, now, repos.session.timezone)
        oldest = max(oldest, age)
    return CreditLine(
        trader=trader.code,
        name=trader.name,
        amount=amount,
        payments=counted,
        oldest_days=oldest,
    )


def build(repos: Repos, *, trader_id: str | None = None, min_days: int = 0) -> CreditReport:
    """Every trader holding unclaimed money, the longest-held first."""
    now = repos.session.clock.now()
    traders = [repos.traders.get(trader_id)] if trader_id else repos.traders.all(TraderFilter(limit=None))
    lines = [
        line
        for trader in traders
        if (line := _line(repos, trader.id, now)) is not None and line.oldest_days >= min_days
    ]
    lines.sort(key=lambda line: (line.oldest_days, line.amount.cents), reverse=True)
    return CreditReport(lines=tuple(lines), as_of=now)


__all__ = ["BUCKETS", "CreditLine", "CreditReport", "bucket_for", "build"]
