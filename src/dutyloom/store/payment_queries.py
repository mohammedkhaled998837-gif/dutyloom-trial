"""Payment queries that read the book rather than change it.

Split from :mod:`dutyloom.store.billing_repo` because the writing side - recording, reversing,
allocating - is the part a reviewer needs to follow closely, and these four reads answer a
different question: how much money is where. :class:`BillingRepo` mixes them in, so every caller
still reaches them through ``repos.billing``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dutyloom.clock import format_instant, parse_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.billing import Payment
from dutyloom.spec.common import int_of, text_of
from dutyloom.store.assessment_totals import ALLOCATIONS, IN_FORCE
from dutyloom.store.db import Session
from dutyloom.store.sql import like_pattern, limit_tail

PAYMENT_COLUMNS = (
    "id, trader_id, amount_cents, method, reference, received_at, notes, created_at, "
    "reversed_at, reversal_reason"
)


# Payouts use positive statement signs. The authority funds a drawback award
# in the same transaction as the corresponding refund payout.
RETURNS = """
    SELECT trader_id, paid_at AS at, 'credit_refund' AS kind,
           COALESCE(reference,id) AS reference, amount_cents AS cents, id AS payout_id FROM credit_refunds
    UNION ALL
    SELECT trader_id, paid_at, 'refund', COALESCE(reference,id), amount_cents, id
      FROM refund_claims WHERE state='paid'
    UNION ALL
    SELECT trader_id, decided_at, 'drawback', id, -claim_amount_cents, id
      FROM drawback_claims WHERE state='paid'
"""


class PaymentQueries:
    """The read side of the payments book: what is unapplied, and where."""

    session: Session

    def get_payment(self, payment_id: str) -> Payment:
        """Read one payment; :class:`BillingRepo` provides the real one."""
        raise NotImplementedError

    def returns_for(self, trader_id: str) -> list[tuple[datetime, str, str, Money]]:
        """The same payouts used to calculate unused receipts, on their own dates."""
        rows = self.session.query(f"SELECT * FROM ({RETURNS}) WHERE trader_id = ? ORDER BY at", (trader_id,))
        return [
            (parse_instant(row["at"]), row["kind"], row["reference"], Money(int_of(row, "cents")))
            for row in rows
        ]

    def return_parts(
        self, trader_id: str, amount: Money, *, except_claim: str | None = None
    ) -> dict[str, int]:
        """Freeze the source receipts in the payout's existing audit event.

        A backdated transfer or a later unallocation must never move a completed
        return from one receipt to another. The write transaction owns this read.
        """
        left = amount.cents
        parts: dict[str, int] = {}
        for row in self.unapplied_all(trader_id=trader_id, except_claim=except_claim):
            taken = min(left, int_of(row, "unapplied_cents"))
            parts[text_of(row, "payment_id")] = taken
            left -= taken
            if not left:
                return parts
        raise DutyloomError(ErrorCode.INVALID_MONEY, "the credit no longer covers this refund")

    def credit_balance(
        self,
        trader_id: str,
        *,
        reserve_claims: bool = False,
        except_claim: str | None = None,
        until: datetime | None = None,
    ) -> Money:
        """Cash held, including pending claims unless asking what can be spent."""
        rows = self.unapplied_all(
            trader_id=trader_id, reserve_claims=reserve_claims, except_claim=except_claim, until=until
        )
        return Money(sum(int_of(row, "unapplied_cents") for row in rows))

    def find_payments(
        self,
        *,
        reference: str | None = None,
        amount_cents: int | None = None,
        trader_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int | None = None,
    ) -> list[Payment]:
        """Payments matching what the desk has in front of it, newest first.

        The bank quotes a reference and the trader quotes an amount, and neither knows the
        payment id this program minted. Each part of the query is optional so a caller can ask
        with whatever they hold, and the answer carries the money still unapplied so a payment
        found this way can be acted on without a second lookup.
        """
        clauses: list[str] = []
        params: list[object] = []
        if reference is not None and reference.strip():
            clauses.append("p.reference LIKE ? ESCAPE '\\'")
            params.append(like_pattern(reference.strip()))
        if amount_cents is not None:
            clauses.append("p.amount_cents = ?")
            params.append(amount_cents)
        if trader_id is not None:
            clauses.append("p.trader_id = ?")
            params.append(trader_id)
        if start is not None:
            clauses.append("p.received_at >= ?")
            params.append(start)
        if end is not None:
            clauses.append("p.received_at < ?")
            params.append(end)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        tail, tail_params = limit_tail(limit)
        sql = f"SELECT {PAYMENT_COLUMNS} FROM payments p{where} ORDER BY p.received_at DESC, p.id DESC {tail}"
        params.extend(tail_params)
        return [Payment.from_row(row) for row in self.session.query(sql, tuple(params))]

    def unapplied_all(
        self,
        *,
        trader_id: str | None = None,
        limit: int | None = None,
        reserve_claims: bool = True,
        except_claim: str | None = None,
        until: datetime | None = None,
    ) -> list[dict[str, object]]:
        """Assign unlinked payouts to the oldest unused receipts, including on old books.

        An allocation above the original assessment is itself surplus. Count only
        the part that covered the charge. Apply the page limit after distributing
        payouts, or a second page could spend the same money again.
        """
        tail, extra = limit_tail(limit)
        stop = format_instant(until or datetime.max.replace(tzinfo=timezone.utc))
        # For an open ledger the allocation table is already the snapshot.
        links = (
            """cutoff AS (SELECT ? AS stop), allocations AS (
            SELECT pa.payment_id,pa.assessment_id AS charge,pa.amount_cents,p.received_at
              FROM payment_allocations pa JOIN payments p ON p.id=pa.payment_id
             WHERE p.reversed_at IS NULL
        )"""
            if until is None
            else ALLOCATIONS
        )
        rows = self.session.query(
            f"""
            WITH {links}, applied AS (
                SELECT pa.payment_id, pa.amount_cents, a.total_cents,
                       SUM(pa.amount_cents) OVER (
                           PARTITION BY a.id ORDER BY pa.received_at, pa.payment_id
                       ) AS running
                  FROM allocations pa JOIN assessments a ON a.id = pa.charge
                  JOIN declarations d ON d.id = a.declaration_id, cutoff
                 WHERE {IN_FORCE} AND a.created_at < stop
            ), used AS (
                SELECT payment_id,
                       SUM(MAX(0, amount_cents - MAX(0, running - total_cents))) AS cents
                  FROM applied GROUP BY payment_id
            ), cash_returns AS (
                SELECT * FROM ({RETURNS}), cutoff WHERE at < stop
            ), linked AS (
                SELECT r.trader_id, part.key AS payment_id, SUM(part.value) AS cents
                  FROM cash_returns r
                  JOIN audit_events e ON e.entity_id = r.payout_id
                   AND ((e.entity='credit_refund' AND e.action='create')
                     OR (e.entity='refund_claim' AND e.action='paid'))
                  JOIN json_each(e.payload, '$.receipt_cents') part
                  JOIN payments p ON p.id=part.key AND p.trader_id=r.trader_id
                 WHERE p.received_at < r.stop
                 GROUP BY r.trader_id, part.key
            ), payouts AS (
                -- Attribute only the unlinked remainder and open reservations by FIFO.
                SELECT trader_id, cents AS amount_cents FROM cash_returns
                UNION ALL
                SELECT trader_id, -cents FROM linked
                UNION ALL
                SELECT trader_id, amount_cents FROM refund_claims
                 WHERE ? AND id IS NOT ? AND state IN ('open', 'submitted', 'approved')
            ), returned AS (
                SELECT trader_id, SUM(amount_cents) AS cents FROM payouts GROUP BY trader_id
            ), receipts AS (
                SELECT p.rowid AS sequence, p.id AS payment_id, p.trader_id, p.reference, p.method,
                       p.amount_cents,p.received_at, t.code AS trader,
                       p.amount_cents - COALESCE(u.cents, 0) - COALESCE(l.cents, 0) AS spare,
                       COALESCE(r.cents, 0) AS spent
                  FROM payments p JOIN traders t ON t.id = p.trader_id
                  LEFT JOIN used u ON u.payment_id = p.id
                  LEFT JOIN linked l ON l.payment_id = p.id
                  LEFT JOIN returned r ON r.trader_id = p.trader_id
                 CROSS JOIN cutoff
                 WHERE p.received_at < stop AND (p.reversed_at IS NULL OR p.reversed_at >= stop)
                   AND (? IS NULL OR p.trader_id = ?)
            ), balances AS (
                SELECT *, MIN(spare, SUM(spare) OVER (
                    PARTITION BY trader_id ORDER BY received_at, sequence
                ) - spent) AS unapplied_cents FROM receipts
            )
            SELECT payment_id, trader_id, reference, method, amount_cents,
                   received_at, trader, unapplied_cents
              FROM balances WHERE unapplied_cents > 0
             ORDER BY received_at, sequence {tail}
            """,
            (stop, stop, stop, reserve_claims, except_claim, trader_id, trader_id, *extra),
        )
        return [dict(row) for row in rows]

    def unallocated(self, payment_id: str) -> Money:
        """Spendable part of this receipt after returns and pending claims."""
        payment = self.get_payment(payment_id)
        for row in self.unapplied_all(trader_id=payment.trader_id):
            if row["payment_id"] == payment_id:
                return Money(int_of(row, "unapplied_cents"))
        return Money.zero()
