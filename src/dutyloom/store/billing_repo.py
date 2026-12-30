"""Persistence for payments, allocations, bonds and bonded transit."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, tzinfo

from dutyloom.clock import UTC, day_window, format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money, require_positive
from dutyloom.spec.billing import Payment, PaymentAllocation
from dutyloom.spec.common import text_of
from dutyloom.spec.enums import PaymentMethod
from dutyloom.store.bond_repo import BondBook
from dutyloom.store.db import Session
from dutyloom.store.payment_queries import PAYMENT_COLUMNS, PaymentQueries
from dutyloom.store.sql import limit_tail, require_window
from dutyloom.store.transit_repo import TransitBook


@dataclass(frozen=True)
class PaymentDraft:
    """Validated input for recording a payment."""

    trader_id: str
    amount: Money
    method: PaymentMethod
    received_at: datetime
    reference: str | None = None
    notes: str | None = None


class BillingRepo(BondBook, TransitBook, PaymentQueries):
    """Reads and writes the billing tables."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # -- payments ---------------------------------------------------------
    def record_payment(self, draft: PaymentDraft) -> Payment:
        self.session.require_occurred(draft.received_at)
        require_positive(draft.amount, what="payment")
        if draft.method is PaymentMethod.TRANSFER:
            existing = self.session.query_one(
                """
                SELECT id FROM payments WHERE trader_id=? AND amount_cents=? AND received_at=?
                    AND reference IS ? AND method=? LIMIT 1
            """,
                (
                    draft.trader_id,
                    draft.amount.cents,
                    format_instant(draft.received_at),
                    draft.reference,
                    draft.method.value,
                ),
            )
            if existing is not None:
                raise DutyloomError(
                    ErrorCode.CONFLICT,
                    "this transfer is already recorded",
                    details={"payment": existing["id"], "reference": draft.reference},
                )
        payment_id = self.session.ids.new(EntityPrefix.PAYMENT)
        self.session.execute(
            """
            INSERT INTO payments (id, trader_id, amount_cents, method, reference, received_at,
                                  notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payment_id,
                draft.trader_id,
                draft.amount.cents,
                draft.method.value,
                draft.reference,
                format_instant(draft.received_at),
                draft.notes,
                format_instant(self.session.clock.now()),
            ),
        )
        self.session.record(
            "payment",
            payment_id,
            "create",
            {"trader_id": draft.trader_id, "amount_cents": draft.amount.cents},
        )
        return self.get_payment(payment_id)

    def get_payment(self, payment_id: str) -> Payment:
        row = self.session.query_one(f"SELECT {PAYMENT_COLUMNS} FROM payments WHERE id = ?", (payment_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "payment not found", details={"id": payment_id})
        return Payment.from_row(row)

    def payments(self, trader_id: str, *, limit: int | None = 50) -> list[Payment]:
        """A trader's payments, newest first. ``limit=None`` reads all of them.

        A trial balance and a statement both add these up, so they pass None: the cap is
        for a listing on a screen, not for a figure somebody is owed.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"SELECT {PAYMENT_COLUMNS} FROM payments WHERE trader_id = ? ORDER BY received_at DESC {tail}",
            (trader_id, *tail_params),
        )
        return [Payment.from_row(row) for row in rows]

    def payments_in_window(
        self,
        *,
        start: datetime,
        end: datetime,
        trader_id: str | None = None,
        limit: int | None = None,
        reversals: bool = False,
    ) -> list[Payment]:
        """Every payment received between two instants, for reconciliation.

        The window is the only bound by default: a statement adds these up, and a cap here
        would make a busy month report less money than it received (docs/lessons.md).
        """
        require_window(start, end)
        stamp = "reversed_at" if reversals else "received_at"
        sql = f"SELECT {PAYMENT_COLUMNS} FROM payments WHERE {stamp} >= ? AND {stamp} < ?"
        params: list[object] = [format_instant(start), format_instant(end)]
        if trader_id is not None:
            sql += " AND trader_id = ?"
            params.append(trader_id)
        tail, tail_params = limit_tail(limit)
        sql += f" ORDER BY {stamp} ASC, id ASC {tail}"
        params.extend(tail_params)
        return [Payment.from_row(row) for row in self.session.query(sql, tuple(params))]

    def payment_on_day(
        self,
        trader_id: str,
        *,
        amount: Money,
        reference: str | None,
        day: date,
        tz: tzinfo = UTC,
    ) -> Payment | None:
        """The payment that already says the same thing on that local day, if there is one.

        An import refuses a row that repeats a receipt, and asking for a page of the trader's
        payments made that check blind past the page: a trader with more receipts than the cap
        could record the same export twice (docs/lessons.md). The day is resolved to the
        instants it spans in the operator's timezone, so the question is one indexed query.
        """
        start, end = day_window(day, tz)
        sql = (
            f"SELECT {PAYMENT_COLUMNS} FROM payments "
            "WHERE trader_id = ? AND amount_cents = ? "
            "AND received_at >= ? AND received_at < ?"
        )
        params: list[object] = [trader_id, amount.cents, format_instant(start), format_instant(end)]
        if reference is None:
            sql += " AND reference IS NULL"
        else:
            sql += " AND reference = ?"
            params.append(reference)
        sql += " ORDER BY received_at ASC"
        rows = self.session.query(sql, tuple(params))
        return Payment.from_row(rows[0]) if rows else None

    def require_not_reversed(self, payment: Payment) -> None:
        """Refuse a second reversal of the same payment, and say when the first was.

        Reversing a payment twice would take the same money out of the ledger twice; the service
        that plans a reversal and the store that records it each refused it, with different
        details.
        """
        if payment.is_reversed:
            raise DutyloomError(
                ErrorCode.PAYMENT_REVERSED,
                "this payment was already reversed",
                details={
                    "id": payment.id,
                    "reversed_at": (payment.reversed_at.isoformat() if payment.reversed_at else ""),
                },
            )

    def reverse_payment(self, payment_id: str, *, reason: str, at: datetime) -> Payment:
        """Mark a payment as returned, keeping it on the record."""
        payment = self.get_payment(payment_id)
        self.session.require_occurred(at)
        self.require_not_reversed(payment)
        self.session.execute(
            "UPDATE payments SET reversed_at = ?, reversal_reason = ? WHERE id = ?",
            (format_instant(at), reason, payment_id),
        )
        self.session.record("payment", payment_id, "reverse", {"reason": reason, "at": format_instant(at)})
        return self.get_payment(payment_id)

    def allocations_for_payment(self, payment_id: str) -> list[PaymentAllocation]:
        """Every allocation one payment made, oldest first."""
        rows = self.session.query(
            "SELECT id, payment_id, assessment_id, amount_cents, created_at "
            "FROM payment_allocations WHERE payment_id = ? ORDER BY created_at ASC, id ASC",
            (payment_id,),
        )
        return [PaymentAllocation.from_row(row) for row in rows]

    def get_allocation(self, allocation_id: str) -> PaymentAllocation:
        found = self.session.query_one(
            "SELECT id, payment_id, assessment_id, amount_cents, created_at "
            "FROM payment_allocations WHERE id = ?",
            (allocation_id,),
        )
        if found is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no allocation with that id",
                details={"id": allocation_id},
            )
        return PaymentAllocation.from_row(found)

    def remove_allocation(self, allocation_id: str) -> PaymentAllocation:
        """Take one allocation off a payment, returning the money to it.

        The row is deleted rather than reversed: an allocation is not a posting of its own, it is
        the link between a payment and a charge, and a link that was made to the wrong charge is
        removed. The audit trail keeps the id, the payment, the assessment and the amount, so the
        correction is visible even though the row is gone.
        """
        allocation = self.get_allocation(allocation_id)
        self.session.record(
            "payment_allocation",
            allocation.id,
            "delete",
            {
                "payment": allocation.payment_id,
                "assessment": allocation.assessment_id,
                "amount_cents": allocation.amount.cents,
            },
        )
        self.session.execute("DELETE FROM payment_allocations WHERE id = ?", (allocation.id,))
        return allocation

    def clear_allocations(self, payment_id: str) -> int:
        """Remove every allocation of one payment, returning how many were removed."""
        rows = self.session.query(
            "SELECT id, assessment_id, amount_cents FROM payment_allocations WHERE payment_id = ?",
            (payment_id,),
        )
        for row in rows:
            self.session.record(
                "payment_allocation",
                text_of(row, "id"),
                "delete",
                {
                    "payment": payment_id,
                    "assessment": text_of(row, "assessment_id"),
                    "amount_cents": int(row["amount_cents"]),
                },
            )
        self.session.execute("DELETE FROM payment_allocations WHERE payment_id = ?", (payment_id,))
        return len(rows)

    def release(self, payment_id: str, assessment_id: str, amount: Money) -> Money:
        """Take money back off an assessment and return it to the payment.

        The money did arrive - this is not a reversal - it was simply applied to the wrong
        charge. The allocation shrinks or disappears, and the payment can be applied again
        somewhere it belongs.
        """
        if amount.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "a release must be positive")
        row = self.session.query_one(
            "SELECT id, amount_cents FROM payment_allocations WHERE payment_id = ? AND assessment_id = ?",
            (payment_id, assessment_id),
        )
        if row is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "this payment has no allocation on that assessment",
                details={"payment": payment_id, "assessment": assessment_id},
            )
        allocated = int(row["amount_cents"])
        if amount.cents > allocated:
            raise DutyloomError(
                ErrorCode.PAYMENT_EXCEEDS_BALANCE,
                "the release is more than this payment put on that assessment",
                details={"allocated_cents": allocated, "requested_cents": amount.cents},
            )
        left = allocated - amount.cents
        if left == 0:
            self.session.execute("DELETE FROM payment_allocations WHERE id = ?", (text_of(row, "id"),))
        else:
            self.session.execute(
                "UPDATE payment_allocations SET amount_cents = ? WHERE id = ?",
                (left, text_of(row, "id")),
            )
        self.session.record(
            "payment",
            payment_id,
            "release",
            {"assessment_id": assessment_id, "amount_cents": amount.cents, "left_cents": left},
        )
        return Money(left)

    def allocate(
        self, payment_id: str, assessment_id: str, amount: Money, *, applied_at: datetime | None = None
    ) -> PaymentAllocation:
        if amount.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "allocation must be positive")
        payment = self.get_payment(payment_id)
        if payment.is_reversed:
            raise DutyloomError(
                ErrorCode.PAYMENT_REVERSED,
                "this payment was reversed; its money is not available",
                details={"payment": payment_id},
            )
        remaining = self.unallocated(payment_id)
        if amount.cents > remaining.cents:
            raise DutyloomError(
                ErrorCode.PAYMENT_EXCEEDS_BALANCE,
                "allocation exceeds the unallocated part of the payment",
                details={"payment_id": payment_id, "remaining_cents": remaining.cents},
            )
        existing = self.session.query(
            "SELECT id, amount_cents FROM payment_allocations WHERE payment_id = ? AND assessment_id = ?",
            (payment_id, assessment_id),
        )
        if existing:
            row = existing[0]
            self.session.execute(
                "UPDATE payment_allocations SET amount_cents = ? WHERE id = ?",
                (int(row["amount_cents"]) + amount.cents, text_of(row, "id")),
            )
            self.session.record(
                "payment",
                payment_id,
                "update",
                {"assessment_id": assessment_id, "allocated_cents": amount.cents},
            )
            return self.get_allocation(text_of(row, "id"))
        allocation_id = self.session.ids.new(EntityPrefix.PAYMENT)
        self.session.execute(
            """
            INSERT INTO payment_allocations (id, payment_id, assessment_id, amount_cents, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                allocation_id,
                payment_id,
                assessment_id,
                amount.cents,
                format_instant(self.session.clock.now()),
            ),
        )
        self.session.record(
            "payment_allocation",
            allocation_id,
            "create",
            {
                "payment_id": payment_id,
                "assessment_id": assessment_id,
                "amount_cents": amount.cents,
                "applied_at": format_instant(applied_at or self.session.clock.now()),
            },
        )
        found = self.session.query_one(
            "SELECT id, payment_id, assessment_id, amount_cents, created_at "
            "FROM payment_allocations WHERE id = ?",
            (allocation_id,),
        )
        if found is None:
            raise DutyloomError(ErrorCode.DATABASE_CORRUPT, "allocation vanished after insert")
        return PaymentAllocation.from_row(found)

    def allocations_for(self, assessment_id: str) -> list[PaymentAllocation]:
        rows = self.session.query(
            "SELECT id, payment_id, assessment_id, amount_cents, created_at "
            "FROM payment_allocations WHERE assessment_id = ? ORDER BY created_at",
            (assessment_id,),
        )
        return [PaymentAllocation.from_row(row) for row in rows]
