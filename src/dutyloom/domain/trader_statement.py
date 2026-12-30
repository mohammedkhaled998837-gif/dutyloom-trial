"""A trader's statement for a period: what was charged, what came in, what is left.

A trader's bookkeeper asks one question at the end of a month - what did we owe you at the
start, what did you charge us, what did we pay, what do we owe now - and the answer has to
add up on its own page. The opening is not stored anywhere: it is what the movements before
the period leave owed, worked out from the same two rules the ledger uses, and the closing is
that opening plus this period's charges less its payments - so a statement for any period adds
up on its own, and one whose period ends now agrees with the balance beside it.

Charges are final assessments, because an assessment that was superseded is not what the
declaration owes; payments are the ones that were not reversed, because a reversed payment
put the money back. Both are read through the window queries the reconciliation reports
already use.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.traders import Trader

__all__ = ["StatementLine", "TraderStatement", "TraderStatementService"]

# The instant before every record the ledger can hold, so a window that starts here reaches back
# past the first movement rather than leaving it out of the opening.
FIRST_INSTANT = datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True)
class StatementLine:
    """One movement on the statement: a charge raised or a payment received."""

    at: datetime
    kind: str
    reference: str
    description: str
    amount: Money
    debit: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "at": format_instant(self.at),
            "kind": self.kind,
            "reference": self.reference,
            "description": self.description,
            "amount": self.amount.format(symbol="$"),
            "debit": self.debit,
        }


@dataclass(frozen=True)
class TraderStatement:
    """A period of a trader's account, with the opening worked out and the closing read."""

    trader: Trader
    start: datetime
    end: datetime
    opening: Money
    charges: Money
    payments: Money
    refunded: Money
    closing: Money
    lines: tuple[StatementLine, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader.code,
            "from": format_instant(self.start),
            "to": format_instant(self.end),
            "opening": self.opening.format(symbol="$"),
            "charges": self.charges.format(symbol="$"),
            "payments": self.payments.format(symbol="$"),
            "refunded": self.refunded.format(symbol="$"),
            "closing": self.closing.format(symbol="$"),
            "movements": len(self.lines),
            "rows": [line.to_dict() for line in self.lines],
        }


def in_reading_order(lines: Sequence[StatementLine]) -> list[StatementLine]:
    """The movements oldest first, and a charge before the money that settles it.

    A charge and a receipt can carry the same instant - a file lodged on the morning the bank
    transfer landed - and the charge comes first: the money settles something that already
    existed, and a reader who meets the receipt first believes the trader paid before they were
    billed. The balance was right either way; the story was not.
    """
    return sorted(
        lines,
        key=lambda line: (line.at, 0 if line.kind == "charge" else 1, line.reference),
    )


class TraderStatementService:
    """Builds one trader's statement for a period from the records that own the numbers."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def opening_before(self, trader_id: str, instant: datetime) -> Money:
        """What the trader owed when the period opened, from the movements before it.

        Not the balance beside the statement: that one answers "what is owed now", so a period
        that ended earlier would open on the present and close on it - a trader the desk holds
        $40 for read a page that said they had settled (defect 12). Charges add and receipts
        subtract, the same sign the balance uses, so the page and the balance agree whenever the
        period ends at the instant the balance is read.
        """
        charges = self.repos.assessments.finalised_in_window(
            start=FIRST_INSTANT, end=instant, trader_id=trader_id, strict_end=True
        )
        payments = [
            payment
            for payment in self.repos.billing.payments_in_window(
                start=FIRST_INSTANT, end=instant, trader_id=trader_id, strict_end=True
            )
            if not payment.is_reversed
        ]
        payouts = self.repos.refunds.paid_in_window(start=FIRST_INSTANT, end=instant, trader_id=trader_id)
        return Money(
            sum(assessment.total.cents for assessment in charges)
            - sum(payment.amount.cents for payment in payments)
            - sum(payout.amount.cents for payout in payouts)
        )

    def statement(self, trader_id: str, *, start: datetime, end: datetime) -> TraderStatement:
        """Charge, payment and balance for one trader between two instants, oldest first."""
        trader = self.repos.traders.get(trader_id)
        assessments = self.repos.assessments.finalised_in_window(start=start, end=end, trader_id=trader.id)
        payments = [
            payment
            for payment in self.repos.billing.payments_in_window(start=start, end=end, trader_id=trader.id)
            if not payment.is_reversed
        ]
        payouts = self.repos.refunds.paid_in_window(start=start, end=end, trader_id=trader.id)
        lines: list[StatementLine] = []
        for payout in payouts:
            lines.append(
                StatementLine(
                    at=payout.paid_at or payout.opened_at,
                    kind="refund",
                    reference=payout.reference or payout.id,
                    description=payout.reason,
                    amount=payout.amount,
                    debit=False,
                )
            )
        for assessment in assessments:
            declaration = self.repos.declarations.get(assessment.declaration_id)
            lines.append(
                StatementLine(
                    at=assessment.created_at,
                    kind="charge",
                    reference=declaration.number,
                    description=f"duty and tax assessed, version {assessment.version}",
                    amount=assessment.total,
                    debit=True,
                )
            )
        for payment in payments:
            lines.append(
                StatementLine(
                    at=payment.received_at,
                    kind="payment",
                    reference=payment.reference or payment.method.value,
                    description=f"payment received by {payment.method.value}",
                    amount=payment.amount,
                    debit=False,
                )
            )
        ordered = in_reading_order(lines)
        charges = Money(sum(assessment.total.cents for assessment in assessments))
        paid = Money(sum(payment.amount.cents for payment in payments))
        refunded = Money(sum(payout.amount.cents for payout in payouts))
        opening = self.opening_before(trader.id, start)
        closing = Money(opening.cents + charges.cents - paid.cents - refunded.cents)
        return TraderStatement(
            trader=trader,
            start=start,
            end=end,
            opening=opening,
            charges=charges,
            payments=paid,
            refunded=refunded,
            closing=closing,
            lines=tuple(ordered),
        )
