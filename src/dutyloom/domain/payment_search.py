"""Finding a payment by whatever the bank or the trader is holding.

The bank quotes a reference, the trader quotes an amount and a day, and neither has the payment
id this program minted. The search therefore takes whichever of those the caller has and answers
with the payment, the trader, what is still unapplied and whether the money came back - the
four things a desk needs before it can say anything about the money.

A search that finds nothing is an answer, not a failure: it means the receipt has not been
recorded, and that is the thing to tell the caller.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.billing import Payment

__all__ = ["PaymentSearchService", "PaymentTrace"]


@dataclass(frozen=True)
class PaymentTrace:
    """One payment found by the search, with what a desk needs to act on it."""

    payment: Payment
    trader: str
    unapplied: Money
    allocations: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "payment": self.payment.id,
            "trader": self.trader,
            "amount": self.payment.amount.format(symbol="$"),
            "method": self.payment.method.value,
            "reference": self.payment.reference,
            "received_at": format_instant(self.payment.received_at),
            "unapplied": self.unapplied.format(symbol="$"),
            "allocations": self.allocations,
            "reversed": self.payment.is_reversed,
        }


class PaymentSearchService:
    """Finds payments by reference, amount, trader or day."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def find(
        self,
        *,
        reference: str | None = None,
        amount: str | None = None,
        trader_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        unapplied_only: bool = False,
        limit: int | None = None,
    ) -> dict[str, object]:
        """Search the payments, newest first, with what is still unapplied on each."""
        if reference is None and amount is None and trader_id is None and start is None and end is None:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "give something to search for: a reference, an amount, a trader or a day",
            )
        cents = None if amount is None else Money.parse(amount).cents
        rows: list[PaymentTrace] = []
        for payment in self.repos.billing.find_payments(
            reference=reference,
            amount_cents=cents,
            trader_id=trader_id,
            start=None if start is None else format_instant(start),
            end=None if end is None else format_instant(end),
            limit=limit,
        ):
            unapplied = self.repos.billing.unallocated(payment.id)
            if unapplied_only and unapplied.cents <= 0:
                continue
            rows.append(
                PaymentTrace(
                    payment=payment,
                    trader=self.repos.traders.get(payment.trader_id).code,
                    unapplied=unapplied,
                    allocations=len(self.repos.billing.allocations_for_payment(payment.id)),
                )
            )
        return {
            "found": len(rows),
            "unapplied": Money(sum(row.unapplied.cents for row in rows)).format(symbol="$"),
            "rows": [row.to_dict() for row in rows],
        }
