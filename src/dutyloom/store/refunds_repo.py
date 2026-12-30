"""Persistence for refund claims."""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.spec.enums import RefundState
from dutyloom.spec.refunds import RefundClaim
from dutyloom.store.db import Session
from dutyloom.store.sql import require_window

_COLUMNS = (
    "id, assessment_id, trader_id, amount_cents, reason, state, reference, opened_at, "
    "submitted_at, decided_at, paid_at, decision_note"
)


class RefundsRepo:
    """Reads and writes ``refund_claims``."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        assessment_id: str,
        trader_id: str,
        amount: Money,
        reason: str,
        reference: str | None = None,
    ) -> RefundClaim:
        claim_id = self.session.ids.new(EntityPrefix.REFUND)
        self.session.execute(
            """
            INSERT INTO refund_claims (id, assessment_id, trader_id, amount_cents, reason,
                                       state, reference, opened_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                assessment_id,
                trader_id,
                amount.cents,
                reason,
                RefundState.OPEN.value,
                reference,
                format_instant(self.session.clock.now()),
            ),
        )
        self.session.record(
            "refund_claim", claim_id, "open", {"amount_cents": amount.cents, "reason": reason}
        )
        return self.get(claim_id)

    def record_payout(
        self,
        *,
        assessment_id: str,
        trader_id: str,
        amount: Money,
        reason: str,
        reference: str,
    ) -> RefundClaim:
        """Record money that has already left the account, in one write.

        A drawback payout is decided by its own claim - approved, then paid - so it arrives here
        with the decision behind it. Writing it as an open claim would ask somebody to approve
        the same money twice, and leaving it out of this table would keep it off the trader's
        account entirely (defect 14).
        """
        claim_id = self.session.ids.new(EntityPrefix.REFUND)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO refund_claims (id, assessment_id, trader_id, amount_cents, reason,
                                       state, reference, opened_at, submitted_at, decided_at,
                                       paid_at, decision_note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                assessment_id,
                trader_id,
                amount.cents,
                reason,
                RefundState.PAID.value,
                reference,
                now,
                now,
                now,
                now,
                reason,
            ),
        )
        self.session.record(
            "refund_claim",
            claim_id,
            "pay",
            {"amount_cents": amount.cents, "reason": reason, "assessment": assessment_id},
        )
        return self.get(claim_id)

    def get(self, claim_id: str) -> RefundClaim:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM refund_claims WHERE id = ?", (claim_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "no refund claim with that id", details={"id": claim_id})
        return RefundClaim.from_row(row)

    def open_claims(self) -> list[RefundClaim]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM refund_claims "
            "WHERE state IN ('open', 'submitted', 'approved') ORDER BY opened_at ASC"
        )
        return [RefundClaim.from_row(row) for row in rows]

    def all(self, *, trader_id: str | None = None) -> list[RefundClaim]:
        """Every claim ever opened, oldest first, optionally for one trader.

        Reports need the rejected and paid ones too - a refund report that only saw the
        open claims could not say what the ledger has already given back.
        """
        if trader_id:
            rows = self.session.query(
                f"SELECT {_COLUMNS} FROM refund_claims WHERE trader_id = ? ORDER BY opened_at ASC",
                (trader_id,),
            )
        else:
            rows = self.session.query(f"SELECT {_COLUMNS} FROM refund_claims ORDER BY opened_at ASC")
        return [RefundClaim.from_row(row) for row in rows]

    def paid_in_window(
        self, *, start: datetime, end: datetime, trader_id: str | None = None
    ) -> list[RefundClaim]:
        """Refunds that left the account between two instants."""
        require_window(start, end)
        sql = f"SELECT {_COLUMNS} FROM refund_claims WHERE state = 'paid' AND paid_at >= ? AND paid_at < ?"
        params: list[object] = [format_instant(start), format_instant(end)]
        if trader_id is not None:
            sql += " AND trader_id = ?"
            params.append(trader_id)
        sql += " ORDER BY paid_at ASC"
        return [RefundClaim.from_row(row) for row in self.session.query(sql, tuple(params))]

    def for_assessment(self, assessment_id: str) -> list[RefundClaim]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM refund_claims WHERE assessment_id = ? ORDER BY opened_at ASC",
            (assessment_id,),
        )
        return [RefundClaim.from_row(row) for row in rows]

    def for_trader(self, trader_id: str) -> list[RefundClaim]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM refund_claims WHERE trader_id = ? ORDER BY opened_at ASC",
            (trader_id,),
        )
        return [RefundClaim.from_row(row) for row in rows]

    def paid_total_for(self, assessment_id: str) -> int:
        """Cents already paid back on one assessment."""
        return self.session.count(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM refund_claims "
            "WHERE assessment_id = ? AND state = 'paid'",
            (assessment_id,),
        )

    def set_amount(self, claim_id: str, amount: Money) -> RefundClaim:
        """Correct a claim's amount while it is still open; the caller has checked the ceiling."""
        claim = self.get(claim_id)
        self.session.execute(
            "UPDATE refund_claims SET amount_cents = ? WHERE id = ?", (amount.cents, claim_id)
        )
        self.session.record(
            "refund_claim",
            claim_id,
            "update",
            {"amount_cents": amount.cents, "was_cents": claim.amount.cents},
        )
        return self.get(claim_id)

    def transition(
        self,
        claim_id: str,
        state: RefundState,
        *,
        note: str | None = None,
        reference: str | None = None,
        at: datetime | None = None,
        receipt_cents: dict[str, int] | None = None,
    ) -> RefundClaim:
        """Move a claim on, stamping the column that belongs to the new state."""
        claim = self.get(claim_id)
        instant = at or self.session.clock.now()
        self.session.require_occurred(instant)
        moment = format_instant(instant)
        column = {
            RefundState.SUBMITTED: "submitted_at",
            RefundState.APPROVED: "decided_at",
            RefundState.REJECTED: "decided_at",
            RefundState.PAID: "paid_at",
        }.get(state)
        assignments = ["state = ?"]
        params: list[object] = [state.value]
        if column:
            assignments.append(f"{column} = ?")
            params.append(moment)
        if note is not None:
            assignments.append("decision_note = ?")
            params.append(note)
        if reference is not None:
            assignments.append("reference = ?")
            params.append(reference)
        params.append(claim_id)
        self.session.execute(f"UPDATE refund_claims SET {', '.join(assignments)} WHERE id = ?", tuple(params))
        detail: dict[str, object] = {"from": claim.state.value, "note": note or ""}
        if receipt_cents:
            detail["receipt_cents"] = receipt_cents
        self.session.record("refund_claim", claim_id, state.value, detail)
        return self.get(claim_id)


__all__ = ["RefundsRepo"]
