"""Shipments: the transport fact a declaration is made about.

One shipment may carry several declarations - a split consignment, a
provisional then a supplementary declaration - so shipment state is tracked
separately from declaration state. A shipment is cleared only when every
declaration against it has been released.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Any, Final

from dutyloom.clock import UTC, day_of
from dutyloom.spec.common import (
    Row,
    enum_of,
    instant_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import ShipmentMode, ShipmentStatus

REFERENCE_MAX_LENGTH: Final = 40


@dataclass(frozen=True)
class Shipment:
    """A consignment arriving on a carrier at a port on a date."""

    id: str
    reference: str
    trader_id: str
    mode: ShipmentMode
    carrier: str | None
    vessel: str | None
    port_code: str
    arrival_at: datetime
    status: ShipmentStatus
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None

    def days_to_arrival(self, today: date, tz: tzinfo = UTC) -> int:
        """Whole desk days until the shipment is due, negative once it is overdue.

        The arrival is a stored instant, so the day it lands on is the desk's day: a shipment
        due at 23:00 in Cairo is due today, not tomorrow because UTC has not reached midnight.
        """
        return (day_of(self.arrival_at, tz) - today).days

    @property
    def has_arrived(self) -> bool:
        return self.status is ShipmentStatus.ARRIVED

    @property
    def is_cancelled(self) -> bool:
        """True once the consignment is known not to be coming."""
        return self.status is ShipmentStatus.CANCELLED

    @classmethod
    def from_row(cls, row: Row) -> Shipment:
        return cls(
            id=text_of(row, "id"),
            reference=text_of(row, "reference"),
            trader_id=text_of(row, "trader_id"),
            mode=enum_of(row, "mode", ShipmentMode),
            carrier=optional_text_of(row, "carrier"),
            vessel=optional_text_of(row, "vessel"),
            port_code=text_of(row, "port_code"),
            arrival_at=instant_of(row, "arrival_at"),
            status=enum_of(row, "status", ShipmentStatus),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
            cancelled_at=optional_instant_of(row, "cancelled_at"),
            cancel_reason=optional_text_of(row, "cancel_reason"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "reference": self.reference,
            "trader_id": self.trader_id,
            "mode": self.mode.value,
            "carrier": self.carrier,
            "vessel": self.vessel,
            "port_code": self.port_code,
            "arrival_at": self.arrival_at.isoformat(),
            "status": self.status.value,
            "cancelled_at": self.cancelled_at.isoformat() if self.cancelled_at else None,
            "cancel_reason": self.cancel_reason,
        }


@dataclass(frozen=True)
class ShipmentDraft:
    """Validated input for recording a shipment."""

    reference: str
    trader_id: str
    mode: ShipmentMode
    port_code: str
    arrival_at: datetime
    carrier: str | None = None
    vessel: str | None = None


@dataclass(frozen=True)
class ShipmentClosure:
    """What the store needs to decide whether a shipment may be marked cleared."""

    shipment: Shipment
    open_declarations: int
    last_release: datetime | None = None
