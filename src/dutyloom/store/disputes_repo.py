"""Reads and writes the ``disputes`` table."""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.disputes import Dispute, DisputeNote
from dutyloom.spec.enums import DisputeState
from dutyloom.store.assessment_totals import SAME_PRINCIPAL
from dutyloom.store.db import Session

_COLUMNS = "id, assessment_id, trader_id, reason, state, opened_at, opened_by, resolved_at, resolution"


class DisputesRepo:
    """Arguments about charges, open and settled."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def open(self, assessment_id: str, trader_id: str, reason: str, actor: str) -> Dispute:
        """Open a dispute, refusing a second one on the same charge."""
        existing = self.open_for(assessment_id)
        if existing is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this assessment already has an open dispute",
                details={"assessment": assessment_id, "dispute": existing.id},
            )
        dispute_id = self.session.ids.new(EntityPrefix.DISPUTE)
        self.session.execute(
            """
            INSERT INTO disputes (id, assessment_id, trader_id, reason, state, opened_at,
                                  opened_by, resolved_at, resolution)
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                dispute_id,
                assessment_id,
                trader_id,
                reason,
                DisputeState.OPEN.value,
                format_instant(self.session.clock.now()),
                actor,
            ),
        )
        self.session.record("dispute", dispute_id, "open", {"reason": reason})
        return self.get(dispute_id)

    def get(self, dispute_id: str) -> Dispute:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM disputes WHERE id = ?", (dispute_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "no dispute with that id", details={"id": dispute_id})
        return Dispute.from_row(row)

    def open_for(self, assessment_id: str) -> Dispute | None:
        row = self.session.query_one(
            f"SELECT {_COLUMNS} FROM disputes WHERE assessment_id IN ({SAME_PRINCIPAL}) AND state = ?",
            (assessment_id, DisputeState.OPEN.value),
        )
        return None if row is None else Dispute.from_row(row)

    def for_trader(self, trader_id: str) -> list[Dispute]:
        """Every dispute one trader has ever raised, oldest first."""
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM disputes WHERE trader_id = ? ORDER BY opened_at",
            (trader_id,),
        )
        return [Dispute.from_row(row) for row in rows]

    def all(self) -> list[Dispute]:
        """Every dispute ever raised, oldest first."""
        rows = self.session.query(f"SELECT {_COLUMNS} FROM disputes ORDER BY opened_at")
        return [Dispute.from_row(row) for row in rows]

    def all_open(self) -> list[Dispute]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM disputes WHERE state = ? ORDER BY opened_at",
            (DisputeState.OPEN.value,),
        )
        return [Dispute.from_row(row) for row in rows]

    def settled(self, *, since: datetime | None = None, until: datetime | None = None) -> list[Dispute]:
        """Disputes closed inside the window, oldest settlement first.

        The window is read on ``resolved_at``, not on when the argument started: a report
        about how arguments ended belongs to the month they ended in.
        """
        clauses = ["state <> ?"]
        params: list[object] = [DisputeState.OPEN.value]
        if since is not None:
            clauses.append("resolved_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("resolved_at < ?")
            params.append(format_instant(until))
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM disputes WHERE {' AND '.join(clauses)} ORDER BY resolved_at",
            tuple(params),
        )
        return [Dispute.from_row(row) for row in rows]

    def add_note(self, dispute_id: str, *, body: str, actor: str) -> DisputeNote:
        """Record one thing said about a dispute, with who said it and when."""
        note_id = self.session.ids.new(EntityPrefix.DISPUTE_NOTE)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "INSERT INTO dispute_notes (id, dispute_id, body, actor, created_at) VALUES (?, ?, ?, ?, ?)",
            (note_id, dispute_id, body, actor, now),
        )
        self.session.record("dispute_note", note_id, "add", {"dispute_id": dispute_id})
        return self.get_note(note_id)

    def get_note(self, note_id: str) -> DisputeNote:
        rows = self.session.query(
            "SELECT id, dispute_id, body, actor, created_at FROM dispute_notes WHERE id = ?",
            (note_id,),
        )
        if not rows:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no dispute note with that id",
                details={"id": note_id},
            )
        return DisputeNote.from_row(rows[0])

    def notes(self, dispute_id: str) -> list[DisputeNote]:
        """Everything said about one dispute, oldest first."""
        rows = self.session.query(
            "SELECT id, dispute_id, body, actor, created_at FROM dispute_notes "
            "WHERE dispute_id = ? ORDER BY created_at ASC, id ASC",
            (dispute_id,),
        )
        return [DisputeNote.from_row(row) for row in rows]

    def reopen(self, dispute_id: str, *, reason: str) -> Dispute:
        """Put a closed dispute back in the open queue with the reason it came back.

        The original argument is kept and the new reason is appended to it, so the row reads
        as one argument that was interrupted rather than as a fresh one. The settlement is
        cleared: nothing was settled after all.
        """
        dispute = self.get(dispute_id)
        if dispute.is_open:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this dispute is already open",
                details={"dispute": dispute_id},
            )
        reason_text = f"{dispute.reason}\nreopened: {reason}"
        self.session.execute(
            "UPDATE disputes SET state = ?, reason = ?, resolved_at = NULL, resolution = NULL WHERE id = ?",
            (DisputeState.OPEN.value, reason_text, dispute_id),
        )
        self.session.record("dispute", dispute_id, "reopen", {"reason": reason})
        return self.get(dispute_id)

    def settle(self, dispute_id: str, *, resolution: str, withdrawn: bool) -> Dispute:
        """Close a dispute: resolved in the client's favour or withdrawn by them."""
        dispute = self.get(dispute_id)
        if not dispute.is_open:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this dispute is already closed",
                details={"dispute": dispute_id, "state": dispute.state.value},
            )
        state = DisputeState.WITHDRAWN if withdrawn else DisputeState.RESOLVED
        self.session.execute(
            "UPDATE disputes SET state = ?, resolved_at = ?, resolution = ? WHERE id = ?",
            (state.value, format_instant(self.session.clock.now()), resolution, dispute_id),
        )
        self.session.record("dispute", dispute_id, state.value, {"resolution": resolution})
        return self.get(dispute_id)


__all__ = ["DisputesRepo"]
