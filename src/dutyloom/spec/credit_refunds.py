"""Money the broker held and gave back.

A credit is a payment no assessment claimed: the client paid, an amendment shrank the
charge, and the difference stayed on the account. Refund claims answer a different
question - money that was charged and should not have been - and they always belong to
an assessment. This is the other half: the broker simply returns what it is holding,
with no charge involved at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.money import Money
from dutyloom.spec.common import Row, instant_of, int_of, optional_text_of, text_of


@dataclass(frozen=True)
class CreditRefund:
    """One payment back to a trader for money nobody claimed."""

    id: str
    trader_id: str
    amount: Money
    reason: str
    reference: str | None
    paid_at: datetime
    actor: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "trader": self.trader_id,
            "amount": self.amount.format(symbol="$"),
            "reason": self.reason,
            "reference": self.reference,
            "paid_at": self.paid_at.isoformat(),
            "actor": self.actor,
        }

    @classmethod
    def from_row(cls, row: Row) -> CreditRefund:
        return cls(
            id=text_of(row, "id"),
            trader_id=text_of(row, "trader_id"),
            amount=Money(int_of(row, "amount_cents")),
            reason=text_of(row, "reason"),
            reference=optional_text_of(row, "reference"),
            paid_at=instant_of(row, "paid_at"),
            actor=text_of(row, "actor"),
        )


__all__ = ["CreditRefund"]
