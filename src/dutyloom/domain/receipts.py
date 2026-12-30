"""The receipt a trader is given for a payment.

A trader's bookkeeper asks for proof of what was received and what it settled, and the answer
is a document about one payment: who paid, how, on what day, which declarations it cleared and
what is still in hand. The internal view of a payment names the assessments it touched; a
receipt names the declarations, because that is the paper the trader has.

Nothing here decides anything: the receipt is read from the payment, its allocations and the
ledger's own view of what is left unapplied, so it cannot disagree with the balance it sits
beside. A reversed payment is reported as reversed rather than hidden, because a receipt that
quietly disappeared would leave the trader holding a paper the file denies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.billing import Payment
from dutyloom.spec.traders import Trader

__all__ = ["Receipt", "ReceiptLine", "ReceiptService"]


@dataclass(frozen=True)
class ReceiptLine:
    """One declaration the payment settled, and how much of the payment went to it."""

    declaration: str
    assessment_id: str
    amount: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "assessment": self.assessment_id,
            "amount": self.amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class Receipt:
    """One payment as the trader is shown it."""

    payment: Payment
    trader: Trader
    lines: tuple[ReceiptLine, ...]
    unapplied: Money

    @property
    def applied(self) -> Money:
        return Money(sum(line.amount.cents for line in self.lines))

    def to_dict(self) -> dict[str, Any]:
        return {
            "receipt": self.payment.id,
            "trader": self.trader.code,
            "trader_name": self.trader.name,
            "amount": self.payment.amount.format(symbol="$"),
            "method": self.payment.method.value,
            "reference": self.payment.reference,
            "received_at": format_instant(self.payment.received_at),
            "reversed": self.payment.is_reversed,
            "reversal_reason": self.payment.reversal_reason,
            "applied": self.applied.format(symbol="$"),
            "unapplied": self.unapplied.format(symbol="$"),
            "settled": len(self.lines),
            "rows": [line.to_dict() for line in self.lines],
        }


class ReceiptService:
    """Builds the receipt for one payment from the records that own the numbers."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def receipt(self, payment_id: str) -> Receipt:
        """One payment, the declarations it settled and what is left of it."""
        payment = self.repos.billing.get_payment(payment_id)
        trader = self.repos.traders.get(payment.trader_id)
        lines: list[ReceiptLine] = []
        for allocation in self.repos.billing.allocations_for_payment(payment.id):
            assessment = self.repos.assessments.get(allocation.assessment_id)
            declaration = self.repos.declarations.get(assessment.declaration_id)
            lines.append(
                ReceiptLine(
                    declaration=declaration.number,
                    assessment_id=assessment.id,
                    amount=allocation.amount,
                )
            )
        lines.sort(key=lambda line: line.declaration)
        return Receipt(
            payment=payment,
            trader=trader,
            lines=tuple(lines),
            unapplied=self.repos.billing.unallocated(payment.id),
        )

    def for_trader(self, trader_id: str, *, limit: int | None = None) -> dict[str, object]:
        """A trader's payments as receipts, newest first, with the money still in hand."""
        trader = self.repos.traders.get(trader_id)
        receipts = [
            self.receipt(payment.id) for payment in self.repos.billing.payments(trader.id, limit=limit)
        ]
        return {
            "trader": trader.code,
            "receipts": len(receipts),
            "unapplied": Money(sum(receipt.unapplied.cents for receipt in receipts)).format(symbol="$"),
            "rows": [receipt.to_dict() for receipt in receipts],
        }
