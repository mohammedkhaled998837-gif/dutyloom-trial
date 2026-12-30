"""Payment queries that read the book rather than change it.

Split from :mod:`dutyloom.store.billing_repo` because the writing side - recording, reversing,
allocating - is the part a reviewer needs to follow closely, and these four reads answer a
different question: how much money is where. :class:`BillingRepo` mixes them in, so every caller
still reaches them through ``repos.billing``.
"""

from __future__ import annotations

from dutyloom.money import Money
from dutyloom.spec.billing import Payment
from dutyloom.store.db import Session
from dutyloom.store.sql import like_pattern, limit_tail

PAYMENT_COLUMNS = (
    "id, trader_id, amount_cents, method, reference, received_at, notes, created_at, "
    "reversed_at, reversal_reason"
)


class PaymentQueries:
    """The read side of the payments book: what is unapplied, and where."""

    session: Session

    def get_payment(self, payment_id: str) -> Payment:
        """Read one payment; :class:`BillingRepo` provides the real one."""
        raise NotImplementedError

    def credit_balance(self, trader_id: str) -> Money:
        """Money received from a trader that no assessment has claimed.

        This is what a downward amendment leaves behind: the payment stays, the
        charge shrinks, and the difference sits on the account until it is refunded
        or used. Reversed payments contribute nothing, because the money left, and
        neither does money already handed back as a credit refund.
        """
        cents = self.session.count(
            """
            SELECT COALESCE(SUM(p.amount_cents), 0)
                 - COALESCE((SELECT SUM(pa.amount_cents)
                               FROM payment_allocations pa
                               JOIN payments ap ON ap.id = pa.payment_id
                              WHERE ap.trader_id = ? AND ap.reversed_at IS NULL), 0)
                 - COALESCE((SELECT SUM(cr.amount_cents)
                               FROM credit_refunds cr
                              WHERE cr.trader_id = ?), 0)
              FROM payments p
             WHERE p.trader_id = ? AND p.reversed_at IS NULL
            """,
            (trader_id, trader_id, trader_id),
        )
        return Money(max(0, cents))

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
            clauses.append("p.received_at <= ?")
            params.append(end)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        tail, tail_params = limit_tail(limit)
        sql = f"SELECT {PAYMENT_COLUMNS} FROM payments p{where} ORDER BY p.received_at DESC, p.id DESC {tail}"
        params.extend(tail_params)
        return [Payment.from_row(row) for row in self.session.query(sql, tuple(params))]

    def unapplied_all(
        self, *, trader_id: str | None = None, limit: int | None = None
    ) -> list[dict[str, object]]:
        """Every payment still holding money no assessment claimed, oldest first.

        The same rule as :meth:`unallocated`, read as one query rather than a payment at a
        time: money the broker is holding for somebody is a queue to work through, and a
        report that walked every payment would read the whole book to find the few.
        """
        params: list[object] = []
        trader_clause = ""
        if trader_id is not None:
            trader_clause = " AND p.trader_id = ?"
            params.append(trader_id)
        rows = self.session.query(
            f"""
            SELECT * FROM (
            SELECT p.id           AS payment_id,
                   p.trader_id    AS trader_id,
                   p.reference    AS reference,
                   p.method       AS method,
                   p.amount_cents AS amount_cents,
                   p.received_at  AS received_at,
                   t.code         AS trader,
                   p.amount_cents - COALESCE(
                       (SELECT SUM(pa.amount_cents)
                          FROM payment_allocations pa
                         WHERE pa.payment_id = p.id), 0) AS unapplied_cents
              FROM payments p
              JOIN traders t ON t.id = p.trader_id
             WHERE p.reversed_at IS NULL{trader_clause}
            ) WHERE unapplied_cents > 0
             ORDER BY received_at ASC, payment_id ASC
            {f"LIMIT {int(limit)}" if limit is not None else ""}
            """,
            tuple(params),
        )
        return [dict(row) for row in rows]

    def unallocated(self, payment_id: str) -> Money:
        """What is left of a payment to allocate.

        A reversed payment has nothing left: the money went back, and its
        allocations were removed, so reading the difference would offer the same
        money again.
        """
        payment = self.get_payment(payment_id)
        if payment.is_reversed:
            return Money.zero()
        allocated = self.session.count(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM payment_allocations WHERE payment_id = ?",
            (payment_id,),
        )
        return Money(payment.amount.cents - allocated)
