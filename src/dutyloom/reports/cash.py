"""What actually moved through the bank in one month.

The month-close report answers what the authority charged; this one answers what
crossed the broker's account. They are different questions and they disagree on
purpose: a payment received in March may settle duty assessed in February, and a
refund paid in March gives back money collected in January.

Money out is kept in its own two lines rather than netted into the collection
figure. A returned payment and a refund are not negative receipts - one is money
that never stayed, the other is money the broker decided to give back - and a report
that subtracts them silently cannot be reconciled against a statement.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.reports.month_close import MonthWindow


@dataclass(frozen=True)
class CashLine:
    """A count and a total, per kind of movement."""

    count: int
    total: Money

    def to_dict(self) -> dict[str, object]:
        return {"count": self.count, "total": self.total.format(symbol="$")}


@dataclass(frozen=True)
class CashReport:
    """One month of the account, with both directions kept apart."""

    window: MonthWindow
    received: CashLine
    returned: CashLine
    refunded: CashLine
    credit_refunded: CashLine
    outstanding: CashLine

    @property
    def net(self) -> Money:
        """Money that stayed in the account: receipts less what went back out."""
        return Money(
            self.received.total.cents
            - self.returned.total.cents
            - self.refunded.total.cents
            - self.credit_refunded.total.cents
        )

    @property
    def balanced(self) -> bool:
        """True when nothing was returned or given back this month."""
        return self.returned.count == 0 and self.refunded.count == 0 and self.credit_refunded.count == 0

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "received": self.received.to_dict(),
                "returned": self.returned.to_dict(),
                "refunded": self.refunded.to_dict(),
                "credit_refunded": self.credit_refunded.to_dict(),
                "outstanding": self.outstanding.to_dict(),
                "net": self.net.format(symbol="$"),
                "balanced": self.balanced,
            }
        )
        return payload


def _line(amounts: list[Money]) -> CashLine:
    total = Money.zero()
    for amount in amounts:
        total = total + amount
    return CashLine(count=len(amounts), total=total)


def build(repos: Repos, window: MonthWindow, *, trader_id: str | None = None) -> CashReport:
    """Build the cash view for one month, for one trader or for everything."""
    payments = repos.billing.payments_in_window(
        start=window.starts_at, end=window.ends_at, trader_id=trader_id
    )
    refunds = repos.refunds.paid_in_window(start=window.starts_at, end=window.ends_at)
    if trader_id is not None:
        refunds = [claim for claim in refunds if claim.trader_id == trader_id]
    outstanding: list[Money] = []
    for assessment in repos.assessments.outstanding(trader_id):
        if assessment.created_at < window.ends_at:
            balance = balance_for(repos, assessment).outstanding
            if balance.cents > 0:
                outstanding.append(balance)
    return CashReport(
        window=window,
        # A receipt that was reversed still came in and then went back out: counting it as
        # received and as returned is the whole story, and leaving it out of received while
        # subtracting it from returned took the same ten pounds off twice (defect 14).
        received=_line([payment.amount for payment in payments]),
        returned=_line([payment.amount for payment in payments if payment.is_reversed]),
        refunded=_line([claim.amount for claim in refunds]),
        credit_refunded=_line(
            [
                refund.amount
                for refund in repos.credit_refunds.in_window(start=window.starts_at, end=window.ends_at)
            ]
        ),
        outstanding=_line(outstanding),
    )


def current_window(today: date) -> MonthWindow:
    """The month a date falls in, for a caller that has no month in mind."""
    return MonthWindow(year=today.year, month=today.month)


__all__ = ["CashLine", "CashReport", "build", "current_window"]
