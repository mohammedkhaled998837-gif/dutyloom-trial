"""Reads and writes the ``write_offs`` table."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from dutyloom.clock import format_instant, parse_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money, require_positive
from dutyloom.spec.write_offs import WriteOff
from dutyloom.store.db import Session
from dutyloom.store.sql import require_window

_COLUMNS = (
    "id, assessment_id, trader_id, amount_cents, reason, written_at, actor, recovered_cents, "
    "restored_at, restore_reason, approved_by"
)


class WriteOffsRepo:
    """Abandoned balances, per assessment and per window."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        assessment_id: str,
        trader_id: str,
        amount: Money,
        reason: str,
        actor: str,
        approved_by: str | None = None,
    ) -> WriteOff:
        write_off_id = self.session.ids.new(EntityPrefix.WRITE_OFF)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO write_offs (id, assessment_id, trader_id, amount_cents, reason,
                                    written_at, actor, approved_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (write_off_id, assessment_id, trader_id, amount.cents, reason, now, actor, approved_by),
        )
        self.session.record(
            "write_off",
            write_off_id,
            "create",
            {
                "assessment_id": assessment_id,
                "amount_cents": amount.cents,
                "reason": reason,
                "approved_by": approved_by,
            },
        )
        return self.get(write_off_id)

    def get(self, write_off_id: str) -> WriteOff:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM write_offs WHERE id = ?", (write_off_id,))
        if row is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no write-off with that id",
                details={"id": write_off_id},
            )
        return WriteOff.from_row(row)

    def for_assessment(self, assessment_id: str) -> list[WriteOff]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM write_offs WHERE assessment_id = ? ORDER BY written_at",
            (assessment_id,),
        )
        return [WriteOff.from_row(row) for row in rows]

    def fit_to_charge(self, old_id: str, new_id: str, room: int, at: datetime) -> None:
        """Carry active write-offs once. Restore only the portion no longer owed.

        Payments have already been carried. A correction can leave less unpaid
        principal than was written off. Retain the original posting for prior closes.
        """
        stamp = format_instant(at)
        for row in self.for_assessment(old_id):
            if row.restored or not row.unrecovered.cents:
                continue
            kept = min(room, row.unrecovered.cents)
            released = row.unrecovered.cents - kept
            room -= kept
            reason = "charge corrected or voided"
            if kept:
                self.session.execute(
                    "UPDATE write_offs SET assessment_id=?, amount_cents=? WHERE id=?",
                    (new_id, kept + row.recovered.cents, row.id),
                )
            else:
                self.session.execute(
                    "UPDATE write_offs SET restored_at=?,restore_reason=? WHERE id=?", (stamp, reason, row.id)
                )
            self.session.record(
                "write_off",
                row.id,
                "carry",
                {
                    "from": old_id,
                    "to": new_id,
                    "effective_at": stamp,
                    "trim_cents": released if kept else 0,
                    "restored_cents": released,
                },
            )

    def trims(self, write_off_id: str) -> list[tuple[datetime, Money]]:
        """The partial restorations needed to read the original write-off."""
        rows = self.session.query(
            """
            SELECT json_extract(payload,'$.effective_at') AS effective_at,
                   json_extract(payload,'$.trim_cents') AS cents FROM audit_events
            WHERE entity='write_off' AND action='carry' AND entity_id=?
              AND json_extract(payload,'$.trim_cents')>0
        """,
            (write_off_id,),
        )
        return [(parse_instant(row["effective_at"]), Money(int(row["cents"]))) for row in rows]

    def require_recovery_total(self, unrecovered: int, amount: Money, declaration: str) -> None:
        """The same rule, asked against a total a caller has already summed.

        A recovery can be spread across several write-offs on one declaration, so the service
        asks the rule about the sum rather than about one row.
        """
        require_positive(amount, what="recovery")
        if amount.cents > unrecovered:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the recovery is larger than what is still written off",
                details={
                    "declaration": declaration,
                    "unrecovered": Money(unrecovered).format(),
                    "requested": amount.format(),
                },
            )

    def require_recovery(self, written: WriteOff, amount: Money) -> None:
        """Refuse a recovery that is nothing, or larger than the debt it puts back.

        The service that takes the money and the store that records it each wrote this out. A
        recovery is one rule: money arrived for a debt that was given up, so it is positive and it
        cannot be more than what is still abandoned.
        """
        require_positive(amount, what="recovery")
        if amount.cents > written.unrecovered.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the recovery is larger than what is still written off",
                details={
                    "write_off": written.id,
                    "unrecovered": written.unrecovered.format(),
                    "requested": amount.format(),
                },
            )

    def recover(self, write_off_id: str, amount: Money, *, received_at: datetime | None = None) -> WriteOff:
        """Mark part of an abandoned balance as collected after all.

        The debt came back. Recording it as a recovery rather than as a plain
        payment is what stops the ledger counting the same money twice: the
        written-off amount and what arrived would otherwise both reduce a charge
        that was only ever owed once.
        """
        if received_at is not None:
            self.session.require_occurred(received_at)
        written = self.get(write_off_id)
        self.require_recovery(written, amount)
        self.session.execute(
            "UPDATE write_offs SET recovered_cents = recovered_cents + ? WHERE id = ?",
            (amount.cents, write_off_id),
        )
        self.session.record(
            "write_off",
            write_off_id,
            "recover",
            {
                "amount_cents": amount.cents,
                "unrecovered_cents": written.unrecovered.cents - amount.cents,
                "received_at": format_instant(received_at or self.session.clock.now()),
            },
        )
        return self.get(write_off_id)

    def unrecovered_for(self, assessment_id: str) -> int:
        """Cents still abandoned on one assessment, after any recoveries."""
        row = self.session.query_one(
            "SELECT COALESCE(SUM(amount_cents - recovered_cents), 0) AS cents"
            " FROM write_offs WHERE assessment_id = ? AND restored_at IS NULL",
            (assessment_id,),
        )
        return int(row["cents"]) if row is not None else 0

    def recovered_for(self, assessment_id: str) -> int:
        """Cents that came back for an abandoned balance still on the record."""
        row = self.session.query_one(
            "SELECT COALESCE(SUM(recovered_cents), 0) AS cents"
            " FROM write_offs WHERE assessment_id = ? AND restored_at IS NULL",
            (assessment_id,),
        )
        return int(row["cents"]) if row is not None else 0

    def restore(self, assessment_id: str, reason: str) -> list[WriteOff]:
        """Undo the write-offs on one assessment, so the debt is owed again.

        Only an untouched write-off can be undone: once money came back against it, the
        decision produced a real movement and undoing it would leave that money
        unexplained.
        """
        rows = [row for row in self.for_assessment(assessment_id) if not row.restored]
        if not rows:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "nothing was written off on this assessment",
                details={"assessment": assessment_id},
            )
        if any(row.recovered.cents for row in rows):
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "money came back against this write-off, so it cannot be undone",
                details={"assessment": assessment_id},
            )
        now = format_instant(self.session.clock.now())
        for row in rows:
            self.session.execute(
                "UPDATE write_offs SET restored_at = ?, restore_reason = ? WHERE id = ?",
                (now, reason, row.id),
            )
            self.session.record("write_off", row.id, "restore", {"reason": reason})
        return self.for_assessment(assessment_id)

    def total_for(self, assessment_id: str) -> int:
        """Cents abandoned on one assessment."""
        return self.session.count(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM write_offs WHERE assessment_id = ?",
            (assessment_id,),
        )

    def for_trader(self, trader_id: str, *, include_restored: bool = False) -> list[WriteOff]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM write_offs WHERE trader_id = ? AND (? OR restored_at IS NULL)"
            " ORDER BY written_at",
            (trader_id, include_restored),
        )
        return [WriteOff.from_row(row) for row in rows]

    def in_window(self, *, start: datetime, end: datetime, trader_id: str | None = None) -> list[WriteOff]:
        require_window(start, end)
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM write_offs "
            "WHERE written_at >= ? AND written_at < ? AND (? IS NULL OR trader_id = ?) ORDER BY written_at",
            (format_instant(start), format_instant(end), trader_id, trader_id),
        )
        result = []
        for raw in rows:
            row = WriteOff.from_row(raw)
            original = row.amount.cents + sum(m.cents for _, m in self.trims(row.id))
            result.append(replace(row, amount=Money(original)))
        return result
