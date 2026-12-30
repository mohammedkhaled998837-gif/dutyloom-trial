"""Refund claims: duty the ledger took and has to give back.

An overpayment happens for ordinary reasons - an assessment is amended downward
after the money arrived, a heading is corrected, a bond draw is reversed. The
ledger already knows the overpayment exists, because allocations and the assessment
total disagree; what it lacked was a record of the claim to get it back.

A claim is deliberately separate from a payment: money coming in and money going
out are different events, and a refund that posted itself as a negative payment
would corrupt every report that adds payments up.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.money import Money
from dutyloom.spec.common import (
    enum_of,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import RefundState


@dataclass(frozen=True)
class RefundClaim:
    """One claim for money back, and where it has got to."""

    id: str
    assessment_id: str
    trader_id: str
    amount: Money
    reason: str
    state: RefundState
    reference: str | None
    opened_at: datetime
    submitted_at: datetime | None = None
    decided_at: datetime | None = None
    paid_at: datetime | None = None
    decision_note: str | None = None

    @property
    def is_open(self) -> bool:
        return self.state in {RefundState.OPEN, RefundState.SUBMITTED, RefundState.APPROVED}

    @classmethod
    def from_row(cls, row: Any) -> RefundClaim:
        return cls(
            id=text_of(row, "id"),
            assessment_id=text_of(row, "assessment_id"),
            trader_id=text_of(row, "trader_id"),
            amount=Money(int_of(row, "amount_cents")),
            reason=text_of(row, "reason"),
            state=enum_of(row, "state", RefundState),
            reference=optional_text_of(row, "reference"),
            opened_at=instant_of(row, "opened_at"),
            submitted_at=optional_instant_of(row, "submitted_at"),
            decided_at=optional_instant_of(row, "decided_at"),
            paid_at=optional_instant_of(row, "paid_at"),
            decision_note=optional_text_of(row, "decision_note"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "assessment_id": self.assessment_id,
            "trader_id": self.trader_id,
            "amount": self.amount.format(symbol="$"),
            "reason": self.reason,
            "state": self.state.value,
            "reference": self.reference,
            "opened_at": format_instant(self.opened_at),
            "submitted_at": format_instant(self.submitted_at) if self.submitted_at else None,
            "decided_at": format_instant(self.decided_at) if self.decided_at else None,
            "paid_at": format_instant(self.paid_at) if self.paid_at else None,
            "decision_note": self.decision_note,
        }


__all__ = ["RefundClaim"]
