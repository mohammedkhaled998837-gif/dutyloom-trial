"""Reads and writes the ``credit_refunds`` table."""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money, require_positive
from dutyloom.spec.credit_refunds import CreditRefund
from dutyloom.store.db import Session

_COLUMNS = "id, trader_id, amount_cents, reason, reference, paid_at, actor"


class CreditRefundsRepo:
    """Money the broker gave back that no charge ever covered."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        trader_id: str,
        amount: Money,
        reason: str,
        reference: str | None,
        paid_at: datetime,
        actor: str,
    ) -> CreditRefund:
        require_positive(amount, what="credit refund")
        refund_id = self.session.ids.new(EntityPrefix.CREDIT_REFUND)
        self.session.execute(
            """
            INSERT INTO credit_refunds (id, trader_id, amount_cents, reason, reference, paid_at, actor)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (refund_id, trader_id, amount.cents, reason, reference, format_instant(paid_at), actor),
        )
        self.session.record(
            "credit_refund",
            refund_id,
            "create",
            {"trader_id": trader_id, "amount_cents": amount.cents, "reason": reason},
        )
        return self.get(refund_id)

    def get(self, refund_id: str) -> CreditRefund:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM credit_refunds WHERE id = ?", (refund_id,))
        if row is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND, "no credit refund with that id", details={"id": refund_id}
            )
        return CreditRefund.from_row(row)

    def for_trader(self, trader_id: str) -> list[CreditRefund]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM credit_refunds WHERE trader_id = ? ORDER BY paid_at",
            (trader_id,),
        )
        return [CreditRefund.from_row(row) for row in rows]

    def total_for(self, trader_id: str) -> int:
        row = self.session.query_one(
            "SELECT COALESCE(SUM(amount_cents), 0) AS cents FROM credit_refunds WHERE trader_id = ?",
            (trader_id,),
        )
        return int(row["cents"]) if row is not None else 0

    def in_window(self, *, start: datetime, end: datetime) -> list[CreditRefund]:
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM credit_refunds WHERE paid_at >= ? AND paid_at <= ? ORDER BY paid_at",
            (format_instant(start), format_instant(end)),
        )
        return [CreditRefund.from_row(row) for row in rows]


__all__ = ["CreditRefundsRepo"]
