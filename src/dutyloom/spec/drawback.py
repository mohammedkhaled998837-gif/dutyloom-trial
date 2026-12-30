"""Drawback claims: duty refunded when goods are re-exported.

A claim is admissible only inside the window the schedule allows, only against
an assessment that was actually paid, and only up to the duty paid. The rate and
the window are configuration so the tool stays jurisdiction-neutral.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.money import Money
from dutyloom.rates import Rate
from dutyloom.spec.common import (
    Row,
    enum_of,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import DrawbackState


@dataclass(frozen=True)
class DrawbackClaim:
    """A claim for duty paid on goods that were later exported."""

    id: str
    trader_id: str
    declaration_id: str
    assessment_id: str
    duty_paid: Money
    claim_rate: Rate
    claim_amount: Money
    window_end: datetime
    state: DrawbackState
    export_reference: str | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime

    def is_within_window(self, instant: datetime) -> bool:
        return instant <= self.window_end

    @classmethod
    def from_row(cls, row: Row) -> DrawbackClaim:
        return cls(
            id=text_of(row, "id"),
            trader_id=text_of(row, "trader_id"),
            declaration_id=text_of(row, "declaration_id"),
            assessment_id=text_of(row, "assessment_id"),
            duty_paid=Money(int_of(row, "duty_paid_cents")),
            claim_rate=Rate(int_of(row, "claim_rate_bp")),
            claim_amount=Money(int_of(row, "claim_amount_cents")),
            window_end=instant_of(row, "window_end"),
            state=enum_of(row, "state", DrawbackState),
            export_reference=optional_text_of(row, "export_reference"),
            decided_at=optional_instant_of(row, "decided_at"),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "trader_id": self.trader_id,
            "declaration_id": self.declaration_id,
            "assessment_id": self.assessment_id,
            "duty_paid": self.duty_paid.format(symbol="$"),
            "claim_rate": self.claim_rate.format(),
            "claim_amount": self.claim_amount.format(symbol="$"),
            "window_end": self.window_end.isoformat(),
            "state": self.state.value,
            "export_reference": self.export_reference,
        }
