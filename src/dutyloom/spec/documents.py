"""The documents a declaration is lodged with.

Customs does not take a declaration on its own: the commercial invoice, the bill of lading,
the certificate of origin and whatever the heading asks for go with it, and the desk checks
them by reference. The reference is what a broker reads off the paper and types in, so it is
stored as written rather than parsed - it is evidence, not a number this program computes
with.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final

from dutyloom.spec.common import Row, instant_of, optional_day_of, optional_text_of, text_of

KIND_MAX_LENGTH: Final = 32
REFERENCE_MAX_LENGTH: Final = 80


@dataclass(frozen=True)
class DeclarationDocument:
    """One document filed against a declaration, by the reference on its face."""

    id: str
    declaration_id: str
    kind: str
    reference: str
    issued_on: date | None
    notes: str | None
    created_at: datetime

    @classmethod
    def from_row(cls, row: Row) -> DeclarationDocument:
        return cls(
            id=text_of(row, "id"),
            declaration_id=text_of(row, "declaration_id"),
            kind=text_of(row, "kind"),
            reference=text_of(row, "reference"),
            issued_on=optional_day_of(row, "issued_on"),
            notes=optional_text_of(row, "notes"),
            created_at=instant_of(row, "created_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "reference": self.reference,
            "issued_on": self.issued_on.isoformat() if self.issued_on else None,
            "notes": self.notes,
        }
