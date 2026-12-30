"""A charge the client is arguing about.

A dispute is not a refusal to pay and not a hold: it is a claim that the assessment
itself is wrong, and until it is settled nobody should be allowed to act as though the
number were final. That is why an open dispute blocks a write-off - abandoning a debt
somebody is disputing concedes the argument without having it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.spec.common import Row, instant_of, optional_instant_of, optional_text_of, text_of
from dutyloom.spec.enums import DisputeState


@dataclass(frozen=True)
class Dispute:
    """One argument about one assessment."""

    id: str
    assessment_id: str
    trader_id: str
    reason: str
    state: DisputeState
    opened_at: datetime
    opened_by: str
    resolved_at: datetime | None = None
    resolution: str | None = None

    @property
    def is_open(self) -> bool:
        return self.state is DisputeState.OPEN

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "assessment": self.assessment_id,
            "trader": self.trader_id,
            "reason": self.reason,
            "state": self.state.value,
            "opened_at": self.opened_at.isoformat(),
            "opened_by": self.opened_by,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolution": self.resolution,
        }

    @classmethod
    def from_row(cls, row: Row) -> Dispute:
        return cls(
            id=text_of(row, "id"),
            assessment_id=text_of(row, "assessment_id"),
            trader_id=text_of(row, "trader_id"),
            reason=text_of(row, "reason"),
            state=DisputeState.parse(text_of(row, "state"), field="dispute state"),
            opened_at=instant_of(row, "opened_at"),
            opened_by=text_of(row, "opened_by"),
            resolved_at=optional_instant_of(row, "resolved_at"),
            resolution=optional_text_of(row, "resolution"),
        )


__all__ = ["Dispute"]


@dataclass(frozen=True)
class DisputeNote:
    """One thing said while a dispute was open, and who said it."""

    id: str
    dispute_id: str
    body: str
    actor: str
    created_at: datetime

    @classmethod
    def from_row(cls, row: Row) -> DisputeNote:
        return cls(
            id=text_of(row, "id"),
            dispute_id=text_of(row, "dispute_id"),
            body=text_of(row, "body"),
            actor=text_of(row, "actor"),
            created_at=instant_of(row, "created_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "dispute": self.dispute_id,
            "body": self.body,
            "actor": self.actor,
            "at": format_instant(self.created_at),
        }
