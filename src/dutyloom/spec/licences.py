"""Import licences for restricted headings.

A restricted heading needs a licence from the named authority, held by the
trader, valid on the date of lodgement, and referenced on the declaration line.
The tool does not decide policy: it only refuses a line whose heading is marked
restricted and whose licence is missing or out of date.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.periods import DatePeriod
from dutyloom.spec.common import Row, instant_of, optional_instant_of, optional_text_of, text_of


@dataclass(frozen=True)
class Licence:
    """A trader's permission to import one restricted heading."""

    id: str
    trader_id: str
    heading_id: str
    authority: str
    reference: str
    period: DatePeriod
    created_at: datetime
    revoked_at: datetime | None = None
    revoke_reason: str | None = None
    renews_id: str | None = None

    def is_valid_on(self, day: date) -> bool:
        return self.period.contains(day)

    def days_left(self, day: date) -> int:
        """Whole days until the licence lapses, negative once it has."""
        return (self.period.end - day).days

    def is_expired(self, day: date) -> bool:
        return self.period.end < day

    @property
    def is_revoked(self) -> bool:
        """True once the authority took the licence back, whatever the period says."""
        return self.revoked_at is not None

    def covers(self, day: date) -> bool:
        """Valid on the day and not revoked: the question the desk actually asks."""
        return not self.is_revoked and self.is_valid_on(day)

    @classmethod
    def from_row(cls, row: Row) -> Licence:
        return cls(
            id=text_of(row, "id"),
            trader_id=text_of(row, "trader_id"),
            heading_id=text_of(row, "heading_id"),
            authority=text_of(row, "authority"),
            reference=text_of(row, "reference"),
            period=DatePeriod.parse(text_of(row, "valid_from"), text_of(row, "valid_to")),
            created_at=instant_of(row, "created_at"),
            revoked_at=optional_instant_of(row, "revoked_at"),
            revoke_reason=optional_text_of(row, "revoke_reason"),
            renews_id=optional_text_of(row, "renews_id"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "trader_id": self.trader_id,
            "heading_id": self.heading_id,
            "authority": self.authority,
            "reference": self.reference,
            "valid_from": self.period.start.isoformat(),
            "valid_to": self.period.end.isoformat(),
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
            "revoke_reason": self.revoke_reason,
            "renews_id": self.renews_id,
        }


@dataclass(frozen=True)
class LicenceDraft:
    """Validated input for registering a licence."""

    trader_id: str
    heading_id: str
    authority: str
    reference: str
    period: DatePeriod
    notes: str | None = None
    renews_id: str | None = None


def licence_notes(row: Row) -> str | None:
    return optional_text_of(row, "notes")


def duplicate_reference(reference: str) -> DutyloomError:
    """The refusal for a licence reference already recorded for a trader and heading.

    The domain checked before writing and the store caught the database's unique violation; each
    wrote the same sentence. Both raise this one, so a caller cannot tell which door refused.
    """
    return DutyloomError(
        ErrorCode.DUPLICATE_REFERENCE,
        "that licence reference is already recorded for this trader and heading",
        details={"reference": reference},
    )
