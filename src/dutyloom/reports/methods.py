"""How the money arrived: payments by method for one month.

Every method carries a different risk. Cash has to be banked, a cheque can bounce, a bond
draw uses up headroom the next declaration needs, and a credit note never arrives at all -
it cancels a charge instead. A month-close figure that adds them all into one number tells
the broker how much came in but not how much of it is safe, so this report keeps the
methods apart and counts reversals where they belong.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.month_close import MonthWindow
from dutyloom.spec.billing import Payment
from dutyloom.spec.enums import PaymentMethod


@dataclass(frozen=True)
class MethodBucket:
    """One payment method inside one month."""

    method: str
    count: int
    received: Money
    reversed_amount: Money

    @property
    def net(self) -> Money:
        return Money(self.received.cents - self.reversed_amount.cents)

    @property
    def reversal_rate_bp(self) -> int:
        """What part of what arrived was taken back, in basis points.

        A method with a high rate is a method that costs somebody a phone call: a cheque that
        bounces arrives, is counted, and leaves again. The rate is the number that survives a
        month being larger than the last one.
        """
        if self.received.cents <= 0:
            return 0
        return self.reversed_amount.cents * 10_000 // self.received.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "count": self.count,
            "received": self.received.format(symbol="$"),
            "reversed": self.reversed_amount.format(symbol="$"),
            "net": self.net.format(symbol="$"),
            "reversal_rate_bp": self.reversal_rate_bp,
        }


@dataclass(frozen=True)
class TraderCollections:
    """One trader's receipts inside the month."""

    trader: str
    count: int
    received: Money
    reversed_amount: Money
    methods: tuple[str, ...]

    @property
    def net(self) -> Money:
        return Money(self.received.cents - self.reversed_amount.cents)

    @property
    def reversal_rate_bp(self) -> int:
        """What part of this trader's payments was taken back, in basis points."""
        if self.received.cents <= 0:
            return 0
        return self.reversed_amount.cents * 10_000 // self.received.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "received": self.received.format(symbol="$"),
            "reversed": self.reversed_amount.format(symbol="$"),
            "net": self.net.format(symbol="$"),
            "methods": list(self.methods),
            "reversal_rate_bp": self.reversal_rate_bp,
        }


@dataclass(frozen=True)
class MethodReport:
    """One month, one row per method that was used."""

    window: MonthWindow
    buckets: tuple[MethodBucket, ...]
    as_of: datetime
    traders: tuple[TraderCollections, ...] = ()

    @property
    def count(self) -> int:
        return sum(bucket.count for bucket in self.buckets)

    @property
    def received(self) -> Money:
        return Money(sum(bucket.received.cents for bucket in self.buckets))

    @property
    def reversed_amount(self) -> Money:
        return Money(sum(bucket.reversed_amount.cents for bucket in self.buckets))

    @property
    def net(self) -> Money:
        return Money(self.received.cents - self.reversed_amount.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.window.label,
            "starts_at": self.window.starts_at.isoformat(),
            "ends_at": self.window.ends_at.isoformat(),
            "as_of": self.as_of.isoformat(),
            "count": self.count,
            "received": self.received.format(symbol="$"),
            "reversed": self.reversed_amount.format(symbol="$"),
            "net": self.net.format(symbol="$"),
            "methods": [bucket.to_dict() for bucket in self.buckets],
            "traders": [row.to_dict() for row in self.traders],
        }


def build(
    repos: Repos,
    window: MonthWindow,
    *,
    trader_id: str | None = None,
    reversed_only: bool = False,
) -> MethodReport:
    """Payments received in the month, grouped by method, biggest net first.

    A reversed payment is still counted in its method's ``received`` - it did arrive - and
    again in ``reversed``, so the net says what stayed. A method nobody used is left out
    instead of shown as a zero row, because a list of empty methods hides the two that
    actually carried the month.
    """
    payments = repos.billing.payments_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id
    )
    returns = repos.billing.payments_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id, reversals=True
    )
    by_method: dict[PaymentMethod, list[Payment]] = {}
    for payment in payments:
        by_method.setdefault(payment.method, []).append(payment)
    for payment in returns:
        by_method.setdefault(payment.method, [])
    buckets: list[MethodBucket] = []
    for method, members in by_method.items():
        reversed_total = sum(payment.amount.cents for payment in returns if payment.method == method)
        buckets.append(
            MethodBucket(
                method=method.value,
                count=len(members),
                received=Money(sum(payment.amount.cents for payment in members)),
                reversed_amount=Money(reversed_total),
            )
        )
    buckets.sort(key=lambda bucket: (-bucket.net.cents, bucket.method))
    if reversed_only:
        buckets = [bucket for bucket in buckets if bucket.reversed_amount.cents > 0]
    return MethodReport(
        window=window,
        buckets=tuple(buckets),
        as_of=repos.session.clock.now(),
        traders=by_trader(repos, payments, returns=returns, reversed_only=reversed_only),
    )


def by_trader(
    repos: Repos,
    payments: list[Payment],
    *,
    returns: list[Payment] | None = None,
    reversed_only: bool = False,
) -> tuple[TraderCollections, ...]:
    """Fold the month's receipts per trader, the largest net first.

    The method view answers how much of the month is safe; this one answers who paid, which is
    the other half of a collection call. ``methods`` names the ways that trader actually used,
    so a trader who has started paying by transfer instead of cheque is visible as a change in
    the list rather than as a fact nobody looked for.
    """
    grouped: dict[str, list[Payment]] = {}
    for payment in payments:
        grouped.setdefault(payment.trader_id, []).append(payment)
    returned: dict[str, list[Payment]] = {}
    if returns is None:
        returns = [payment for payment in payments if payment.is_reversed]
    for payment in returns:
        grouped.setdefault(payment.trader_id, [])
        returned.setdefault(payment.trader_id, []).append(payment)
    rows = [
        TraderCollections(
            trader=repos.traders.get(trader_id).code,
            count=len(members),
            received=Money(sum(member.amount.cents for member in members)),
            reversed_amount=Money(sum(member.amount.cents for member in returned.get(trader_id, []))),
            methods=tuple(sorted({member.method.value for member in members + returned.get(trader_id, [])})),
        )
        for trader_id, members in grouped.items()
    ]
    rows.sort(key=lambda row: (-row.net.cents, row.trader))
    if reversed_only:
        rows = [row for row in rows if row.reversed_amount.cents > 0]
    return tuple(rows)


__all__ = [
    "MethodBucket",
    "MethodReport",
    "TraderCollections",
    "build",
    "by_trader",
]
