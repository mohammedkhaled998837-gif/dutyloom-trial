"""Traders: the parties a declaration is made for and against.

A trader is blocked or closed explicitly, never implicitly. A blocked trader can
still be read and reported on, but no new declaration may be lodged against
them until the block is lifted - and the block is an audited transition.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from dutyloom.money import Money
from dutyloom.spec.common import (
    Row,
    enum_of,
    instant_of,
    int_of,
    optional_int_of,
    optional_text_of,
    text_of,
)
from dutyloom.spec.enums import TraderKind, TraderStatus

CODE_MAX_LENGTH: Final = 24
NAME_MAX_LENGTH: Final = 160
NOTES_MAX_LENGTH: Final = 2000


@dataclass(frozen=True)
class Trader:
    """An importer, exporter or both, with credit terms and a status."""

    id: str
    code: str
    name: str
    kind: TraderKind
    status: TraderStatus
    tax_id: str | None
    email: str | None
    credit_terms_days: int
    notes: str | None
    created_at: datetime
    updated_at: datetime
    credit_limit: Money | None = None

    @property
    def has_credit_limit(self) -> bool:
        """True when the trader is trading against a ceiling."""
        return self.credit_limit is not None

    @property
    def can_declare(self) -> bool:
        return self.status is TraderStatus.ACTIVE

    @classmethod
    def from_row(cls, row: Row) -> Trader:
        return cls(
            id=text_of(row, "id"),
            code=text_of(row, "code"),
            name=text_of(row, "name"),
            kind=enum_of(row, "kind", TraderKind),
            status=enum_of(row, "status", TraderStatus),
            tax_id=optional_text_of(row, "tax_id"),
            email=optional_text_of(row, "email"),
            credit_terms_days=int_of(row, "credit_terms_days"),
            notes=optional_text_of(row, "notes"),
            credit_limit=_limit_of(row),
            created_at=instant_of(row, "created_at"),
            updated_at=instant_of(row, "updated_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "kind": self.kind.value,
            "status": self.status.value,
            "tax_id": self.tax_id,
            "email": self.email,
            "credit_terms_days": self.credit_terms_days,
            "notes": self.notes,
            "credit_limit": self.credit_limit.format(symbol="$") if self.credit_limit else None,
        }


def _limit_of(row: Row) -> Money | None:
    """The credit ceiling, or None when the trader trades without one."""
    cents = optional_int_of(row, "credit_limit_cents")
    return None if cents is None else Money(cents)


@dataclass(frozen=True)
class TraderDraft:
    """Validated input for registering a trader."""

    code: str
    name: str
    kind: TraderKind
    tax_id: str | None = None
    email: str | None = None
    credit_terms_days: int = 0
    notes: str | None = None
