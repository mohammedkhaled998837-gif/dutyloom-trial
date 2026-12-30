"""Persistence for drawback claims."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.rates import Rate
from dutyloom.spec.drawback import DrawbackClaim
from dutyloom.spec.enums import DrawbackState
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail

_COLUMNS = (
    "id, trader_id, declaration_id, assessment_id, duty_paid_cents, claim_rate_bp, "
    "claim_amount_cents, window_end, state, export_reference, decided_at, created_at, updated_at"
)


@dataclass(frozen=True)
class DrawbackDraft:
    """Validated input for opening a claim."""

    trader_id: str
    declaration_id: str
    assessment_id: str
    duty_paid: Money
    claim_rate: Rate
    claim_amount: Money
    window_end: str
    export_reference: str | None = None


class DrawbackRepo:
    """Reads and writes the ``drawback_claims`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: DrawbackDraft) -> DrawbackClaim:
        claim_id = self.session.ids.new(EntityPrefix.DRAWBACK)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO drawback_claims (id, trader_id, declaration_id, assessment_id,
                                         duty_paid_cents, claim_rate_bp, claim_amount_cents,
                                         window_end, state, export_reference, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                draft.trader_id,
                draft.declaration_id,
                draft.assessment_id,
                draft.duty_paid.cents,
                draft.claim_rate.basis_points,
                draft.claim_amount.cents,
                draft.window_end,
                DrawbackState.DRAFT.value,
                draft.export_reference,
                now,
                now,
            ),
        )
        self.session.record(
            "drawback_claim",
            claim_id,
            "create",
            {"assessment_id": draft.assessment_id, "claim_amount_cents": draft.claim_amount.cents},
        )
        return self.get(claim_id)

    def get(self, claim_id: str) -> DrawbackClaim:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM drawback_claims WHERE id = ?", (claim_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "drawback claim not found", details={"id": claim_id})
        return DrawbackClaim.from_row(row)

    def state_before(self, claim: DrawbackClaim, end: datetime) -> DrawbackState | None:
        """A later approval, payout or withdrawal cannot change a previous close."""
        if claim.created_at >= end:
            return None
        if claim.updated_at < end:
            return claim.state
        first = self.session.scalar(
            "SELECT json_extract(payload,'$.from') FROM audit_events WHERE entity='drawback_claim' "
            "AND action='transition' AND entity_id=? AND at >= ? ORDER BY at,rowid LIMIT 1",
            (claim.id, format_instant(end)),
        )
        return DrawbackState(first) if first else claim.state

    def for_assessment(self, assessment_id: str) -> list[DrawbackClaim]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM drawback_claims WHERE assessment_id = ? ORDER BY created_at",
            (assessment_id,),
        )
        return [DrawbackClaim.from_row(row) for row in rows]

    def all(self, state: DrawbackState | None = None, *, limit: int | None = 50) -> list[DrawbackClaim]:
        """Claims, oldest window first. ``limit=None`` reads every one.

        A queue of claims to work through is read whole: the drafts count and the money they
        carry are totals, and a page would under-report both.
        """
        tail, tail_params = limit_tail(limit)
        if state is None:
            rows = self.session.query(
                f"SELECT {_COLUMNS} FROM drawback_claims ORDER BY window_end {tail}",
                tuple(tail_params),
            )
        else:
            rows = self.session.query(
                f"SELECT {_COLUMNS} FROM drawback_claims WHERE state = ? ORDER BY window_end {tail}",
                (state.value, *tail_params),
            )
        return [DrawbackClaim.from_row(row) for row in rows]

    def set_export_reference(self, claim_id: str, export_reference: str) -> DrawbackClaim:
        """Record the re-export reference on a claim that has not been decided yet."""
        current = self.get(claim_id)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "UPDATE drawback_claims SET export_reference = ?, updated_at = ? WHERE id = ?",
            (export_reference, now, claim_id),
        )
        self.session.record(
            "drawback_claim",
            claim_id,
            "amend",
            {"from": current.export_reference, "to": export_reference},
        )
        return self.get(claim_id)

    def set_state(self, claim_id: str, state: DrawbackState) -> DrawbackClaim:
        current = self.get(claim_id)
        if current.state is state:
            return current
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "UPDATE drawback_claims SET state = ?, decided_at = ?, updated_at = ? WHERE id = ?",
            (state.value, now, now, claim_id),
        )
        self.session.record(
            "drawback_claim",
            claim_id,
            "transition",
            {"from": current.state.value, "to": state.value},
        )
        return self.get(claim_id)
