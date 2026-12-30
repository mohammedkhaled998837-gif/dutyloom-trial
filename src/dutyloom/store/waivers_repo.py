"""Reads and writes the ``interest_waivers`` table.

A waiver is a decision, not an adjustment: it says the ledger will keep reporting what the
waiting cost but the broker has decided not to charge it, and it keeps the reason on the
record. That is why it is a row of its own rather than a flag on the assessment - a waiver
can be revoked, and when it is, the interest that was always being computed comes back
without anybody having to recompute anything.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.common import (
    instant_of,
    optional_day_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)
from dutyloom.store.assessment_totals import SAME_PRINCIPAL
from dutyloom.store.db import Session

_COLUMNS = (
    "id, declaration_id, assessment_id, reason, waived_at, waived_by, revoked_at, revoke_reason, expires_on"
)


@dataclass(frozen=True)
class InterestWaiver:
    """One decision not to charge the interest a balance has run up."""

    id: str
    declaration_id: str
    assessment_id: str
    reason: str
    waived_at: datetime
    waived_by: str
    revoked_at: datetime | None = None
    revoke_reason: str | None = None
    expires_on: date | None = None

    def is_active_on(self, day: date) -> bool:
        """True while the decision stands: not revoked, and not past its own expiry."""
        if self.revoked_at is not None:
            return False
        return self.expires_on is None or self.expires_on >= day

    @property
    def is_active(self) -> bool:
        """True unless the waiver was revoked; an expiry is a date, not a revocation."""
        return self.revoked_at is None

    @classmethod
    def from_row(cls, row: Any) -> InterestWaiver:
        return cls(
            id=text_of(row, "id"),
            declaration_id=text_of(row, "declaration_id"),
            assessment_id=text_of(row, "assessment_id"),
            reason=text_of(row, "reason"),
            waived_at=instant_of(row, "waived_at"),
            waived_by=text_of(row, "waived_by"),
            revoked_at=optional_instant_of(row, "revoked_at"),
            revoke_reason=optional_text_of(row, "revoke_reason"),
            expires_on=optional_day_of(row, "expires_on"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "declaration_id": self.declaration_id,
            "assessment_id": self.assessment_id,
            "reason": self.reason,
            "waived_at": self.waived_at.isoformat(),
            "waived_by": self.waived_by,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
            "revoke_reason": self.revoke_reason,
            "expires_on": self.expires_on.isoformat() if self.expires_on else None,
            "active": self.is_active,
        }


class InterestWaiversRepo:
    """The waiver history, one row per decision."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def waive(
        self,
        *,
        declaration_id: str,
        assessment_id: str,
        reason: str,
        actor: str,
        expires_on: date | None = None,
    ) -> InterestWaiver:
        note = reason.strip()
        if not note:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "waiving interest needs a reason on the record",
                details={"declaration_id": declaration_id},
            )
        if self.active_for(assessment_id) is not None:
            raise DutyloomError(
                ErrorCode.DUPLICATE_REFERENCE,
                "interest is already waived on this assessment",
                details={"assessment_id": assessment_id},
            )
        if expires_on is not None and expires_on < self.session.today():
            raise DutyloomError(
                ErrorCode.INVALID_DATE,
                "a waiver cannot expire before it is made",
                details={"expires_on": expires_on.isoformat()},
            )
        waiver_id = self.session.ids.new(EntityPrefix.WAIVER)
        self.session.execute(
            """
            INSERT INTO interest_waivers (id, declaration_id, assessment_id, reason,
                                          waived_at, waived_by, revoked_at, revoke_reason,
                                          expires_on)
            VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?)
            """,
            (
                waiver_id,
                declaration_id,
                assessment_id,
                note,
                format_instant(self.session.clock.now()),
                actor,
                expires_on.isoformat() if expires_on else None,
            ),
        )
        self.session.record(
            "interest_waiver", waiver_id, "waive", {"assessment_id": assessment_id, "reason": note}
        )
        return self.get(waiver_id)

    def get(self, waiver_id: str) -> InterestWaiver:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM interest_waivers WHERE id = ?", (waiver_id,))
        if row is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND, "no interest waiver with that id", details={"id": waiver_id}
            )
        return InterestWaiver.from_row(row)

    def active_for(self, assessment_id: str, *, on: date | None = None) -> InterestWaiver | None:
        """The waiver standing on a day - today unless the caller says otherwise.

        An expired waiver is not active, but it is still there: the row is what says the
        decision was made and when it ran out, which is exactly what an auditor asks.
        """
        day = on or self.session.today()
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM interest_waivers "
            f"WHERE assessment_id IN ({SAME_PRINCIPAL}) AND revoked_at IS NULL ORDER BY waived_at DESC",
            (assessment_id,),
        )
        for row in rows:
            waiver = InterestWaiver.from_row(row)
            if waiver.is_active_on(day):
                return waiver
        return None

    def require_active_for(self, assessment_id: str, *, what: str = "renew") -> InterestWaiver:
        """The active waiver on an assessment, or the refusal both doors used to build themselves.

        Renewing and revoking ask the same question of the same row, and each built its own
        sentence, so a broker could be told there was nothing to renew while the same declaration
        still had something to revoke. One refusal, in the place that reads the row.
        """
        waiver = self.active_for(assessment_id)
        if waiver is None:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"this declaration has no active interest waiver to {what}"
                if what == "renew"
                else "this declaration has no active interest waiver",
                details={"assessment_id": assessment_id},
            )
        return waiver

    def expired(self, *, on: date | None = None) -> list[InterestWaiver]:
        """Waivers that ran out on their own date rather than being revoked."""
        day = on or self.session.today()
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM interest_waivers "
            "WHERE revoked_at IS NULL AND expires_on IS NOT NULL AND expires_on < ? "
            "ORDER BY expires_on",
            (day.isoformat(),),
        )
        return [InterestWaiver.from_row(row) for row in rows]

    def for_declaration(self, declaration_id: str) -> list[InterestWaiver]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM interest_waivers WHERE declaration_id = ? ORDER BY waived_at",
            (declaration_id,),
        )
        return [InterestWaiver.from_row(row) for row in rows]

    def all_active(self) -> list[InterestWaiver]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM interest_waivers WHERE revoked_at IS NULL ORDER BY waived_at"
        )
        return [InterestWaiver.from_row(row) for row in rows]

    def all_waivers(self) -> list[InterestWaiver]:
        """Every decision ever recorded, revoked and expired ones included."""
        rows = self.session.query(f"SELECT {_COLUMNS} FROM interest_waivers ORDER BY waived_at")
        return [InterestWaiver.from_row(row) for row in rows]

    def extend(self, waiver_id: str, *, until: date | None, reason: str) -> InterestWaiver:
        """Move a waiver's last day, keeping the original decision and its history.

        Renewing is not a new decision, so it does not create a new row: the reason for the
        extension is appended to the waiver's own reason, and the audit trail keeps the old
        date. A trader asking why a charge did not restart can be shown one line that says
        when it was first waived and when that was extended.
        """
        waiver = self.get(waiver_id)
        if not waiver.is_active:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this waiver was revoked and cannot be extended",
                details={"id": waiver_id},
            )
        note = reason.strip()
        if not note:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "extending a waiver needs a reason on the record",
                details={"id": waiver_id},
            )
        if until is not None and until < self.session.today():
            raise DutyloomError(
                ErrorCode.INVALID_DATE,
                "a waiver cannot be extended to a day that has passed",
                details={"until": until.isoformat()},
            )
        self.session.execute(
            "UPDATE interest_waivers SET expires_on = ?, reason = ? WHERE id = ?",
            (
                until.isoformat() if until else None,
                f"{waiver.reason} (extended: {note})",
                waiver_id,
            ),
        )
        self.session.record(
            "interest_waiver",
            waiver_id,
            "extend",
            {"until": until.isoformat() if until else "", "reason": note},
        )
        return self.get(waiver_id)

    def revoke(self, waiver_id: str, *, reason: str) -> InterestWaiver:
        waiver = self.get(waiver_id)
        if not waiver.is_active:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this waiver was already revoked",
                details={"id": waiver_id},
            )
        note = reason.strip()
        if not note:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "revoking a waiver needs a reason on the record",
                details={"id": waiver_id},
            )
        self.session.execute(
            "UPDATE interest_waivers SET revoked_at = ?, revoke_reason = ? WHERE id = ?",
            (format_instant(self.session.clock.now()), note, waiver_id),
        )
        self.session.record("interest_waiver", waiver_id, "revoke", {"reason": note})
        return self.get(waiver_id)
