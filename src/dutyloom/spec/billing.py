"""Payments, bonds and bonded transit movements.

Money comes in against a trader and is allocated to assessments. A bond is a
deferred-duty facility with a hard limit: the sum of duties currently deferred
under it may never exceed the limit, and a bond that has expired defers
nothing. A transit movement is a bonded journey that must be closed before its
deadline or it is reported as expired.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Any, Final

from dutyloom.clock import UTC, day_of
from dutyloom.money import Money
from dutyloom.spec.common import (
    Row,
    enum_of,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import BondKind, BondState, PaymentMethod, TransitState

REFERENCE_MAX_LENGTH: Final = 60


@dataclass(frozen=True)
class Payment:
    """Money received from a trader, before it is allocated to assessments."""

    id: str
    trader_id: str
    amount: Money
    method: PaymentMethod
    reference: str | None
    received_at: datetime
    notes: str | None
    created_at: datetime
    reversed_at: datetime | None = None
    reversal_reason: str | None = None

    @property
    def is_reversed(self) -> bool:
        """True once the money went back to the payer."""
        return self.reversed_at is not None

    @classmethod
    def from_row(cls, row: Row) -> Payment:
        return cls(
            id=text_of(row, "id"),
            trader_id=text_of(row, "trader_id"),
            amount=Money(int_of(row, "amount_cents")),
            method=enum_of(row, "method", PaymentMethod),
            reference=optional_text_of(row, "reference"),
            received_at=instant_of(row, "received_at"),
            notes=optional_text_of(row, "notes"),
            created_at=instant_of(row, "created_at"),
            reversed_at=optional_instant_of(row, "reversed_at"),
            reversal_reason=optional_text_of(row, "reversal_reason"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "trader_id": self.trader_id,
            "amount": self.amount.format(symbol="$"),
            "method": self.method.value,
            "reference": self.reference,
            "received_at": self.received_at.isoformat(),
            "notes": self.notes,
            "reversed_at": self.reversed_at.isoformat() if self.reversed_at else None,
            "reversal_reason": self.reversal_reason,
        }


@dataclass(frozen=True)
class PaymentAllocation:
    """The part of a payment applied to one assessment."""

    id: str
    payment_id: str
    assessment_id: str
    amount: Money
    created_at: datetime

    @classmethod
    def from_row(cls, row: Row) -> PaymentAllocation:
        return cls(
            id=text_of(row, "id"),
            payment_id=text_of(row, "payment_id"),
            assessment_id=text_of(row, "assessment_id"),
            amount=Money(int_of(row, "amount_cents")),
            created_at=instant_of(row, "created_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "payment_id": self.payment_id,
            "assessment_id": self.assessment_id,
            "amount": self.amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class Bond:
    """A deferred-duty facility with a limit and an expiry."""

    id: str
    trader_id: str
    reference: str
    kind: BondKind
    limit: Money
    used: Money
    valid_until: datetime
    state: BondState
    created_at: datetime
    updated_at: datetime
    renews_id: str | None = None
    renewed_by_id: str | None = None

    def available(self) -> Money:
        if self.used.cents >= self.limit.cents:
            return Money.zero()
        return Money(self.limit.cents - self.used.cents)

    def is_usable_at(self, instant: datetime) -> bool:
        return self.state is BondState.ACTIVE and not self.expired_at(instant)

    def expired_at(self, instant: datetime) -> bool:
        """True once the facility has run out, whether it was closed out or timed out.

        The exceptions report and the bonds report each worked this out from the state and the
        validity, with different boundaries. The instant rule lives here.
        """
        if self.state is BondState.EXPIRED:
            return True
        return self.state is not BondState.CLOSED and instant > self.valid_until

    def expired_on(self, day: date, tz: tzinfo = UTC) -> bool:
        """The same question asked about a day, in the desk's day.

        A facility valid until 2026-03-31 covers that day: it is expired from the next one. The
        day it lands on is the desk's day, not UTC's.
        """
        if self.state is BondState.EXPIRED:
            return True
        if self.state is not BondState.ACTIVE:
            return False
        return day_of(self.valid_until, tz) < day

    @classmethod
    def from_row(cls, row: Row) -> Bond:
        return cls(
            id=text_of(row, "id"),
            trader_id=text_of(row, "trader_id"),
            reference=text_of(row, "reference"),
            kind=enum_of(row, "kind", BondKind),
            limit=Money(int_of(row, "limit_cents")),
            used=Money(int_of(row, "used_cents")),
            valid_until=instant_of(row, "valid_until"),
            state=enum_of(row, "state", BondState),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
            renews_id=optional_text_of(row, "renews_id"),
            renewed_by_id=optional_text_of(row, "renewed_by_id"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "trader_id": self.trader_id,
            "reference": self.reference,
            "kind": self.kind.value,
            "limit": self.limit.format(symbol="$"),
            "used": self.used.format(symbol="$"),
            "available": self.available().format(symbol="$"),
            "valid_until": self.valid_until.isoformat(),
            "state": self.state.value,
            "renews_id": self.renews_id,
            "renewed_by_id": self.renewed_by_id,
        }


@dataclass(frozen=True)
class TransitMovement:
    """A bonded journey that must be closed before its deadline."""

    id: str
    declaration_id: str
    bond_id: str
    destination: str
    deadline_at: datetime
    state: TransitState
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    def days_left(self, now: datetime, tz: tzinfo) -> int:
        """Signed desk days to the deadline. Zero can still mean overdue."""
        return (day_of(self.deadline_at, tz) - day_of(now, tz)).days

    def is_overdue(self, instant: datetime) -> bool:
        return self.closed_at is None and (self.state is TransitState.EXPIRED or instant > self.deadline_at)

    @classmethod
    def from_row(cls, row: Row) -> TransitMovement:
        return cls(
            id=text_of(row, "id"),
            declaration_id=text_of(row, "declaration_id"),
            bond_id=text_of(row, "bond_id"),
            destination=text_of(row, "destination"),
            deadline_at=instant_of(row, "deadline_at"),
            state=enum_of(row, "state", TransitState),
            closed_at=optional_instant_of(row, "closed_at"),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "declaration_id": self.declaration_id,
            "bond_id": self.bond_id,
            "destination": self.destination,
            "deadline_at": self.deadline_at.isoformat(),
            "state": self.state.value,
            "closed_at": self.closed_at.isoformat() if self.closed_at else None,
            "late": self.closed_at is not None and self.closed_at > self.deadline_at,
        }
