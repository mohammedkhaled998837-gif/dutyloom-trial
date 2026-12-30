"""Write-offs: a balance the broker has decided nobody will pay.

A write-off is not a payment and not a refund. Nothing arrived and nothing went
back; the charge stops being collectable, and the ledger has to say so on the record
rather than let an aging report chase it for ever. It carries who decided and why,
because the day a debt is abandoned is the day somebody will ask who abandoned it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.money import Money
from dutyloom.spec.common import (
    Row,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)


@dataclass(frozen=True)
class WriteOff:
    """One abandoned balance."""

    id: str
    assessment_id: str
    trader_id: str
    amount: Money
    reason: str
    written_at: datetime
    actor: str
    recovered: Money
    approved_by: str | None = None
    restored_at: datetime | None = None
    restore_reason: str | None = None

    @property
    def restored(self) -> bool:
        """True when the write-off was undone: the debt is owed again."""
        return self.restored_at is not None

    @property
    def unrecovered(self) -> Money:
        """What is still abandoned: a debt can come back after it was given up."""
        return Money(max(0, self.amount.cents - self.recovered.cents))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "assessment_id": self.assessment_id,
            "trader_id": self.trader_id,
            "amount": self.amount.format(symbol="$"),
            "reason": self.reason,
            "written_at": self.written_at.isoformat(),
            "actor": self.actor,
            "recovered": self.recovered.format(symbol="$"),
            "unrecovered": self.unrecovered.format(symbol="$"),
            "approved_by": self.approved_by,
            "restored_at": self.restored_at.isoformat() if self.restored_at else None,
            "restore_reason": self.restore_reason,
        }

    @classmethod
    def from_row(cls, row: Row) -> WriteOff:
        return cls(
            id=text_of(row, "id"),
            assessment_id=text_of(row, "assessment_id"),
            trader_id=text_of(row, "trader_id"),
            amount=Money(int_of(row, "amount_cents")),
            reason=text_of(row, "reason"),
            written_at=instant_of(row, "written_at"),
            actor=text_of(row, "actor"),
            recovered=Money(int_of(row, "recovered_cents")),
            approved_by=optional_text_of(row, "approved_by"),
            restored_at=optional_instant_of(row, "restored_at"),
            restore_reason=optional_text_of(row, "restore_reason"),
        )
