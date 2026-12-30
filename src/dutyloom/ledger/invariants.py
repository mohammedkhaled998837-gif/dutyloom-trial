"""Accounting identities the database must satisfy, checked in one pass.

Integrity checks answer "is this file a database". These answer "does this ledger
add up": every charge equals the sum of its own parts, no payment allocated more
than it received, no allocation sits on a voided charge, and the money held on
account is what the payments say it is.

They are cheap SQL, so they run in CI against a built database and in production
before anyone trusts a report. A violation names the row, so the answer is a place
to look rather than a number to worry about.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.spec.common import text_of
from dutyloom.store.db import Session


@dataclass(frozen=True)
class Violation:
    """One row that breaks one identity."""

    check: str
    entity: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"check": self.check, "entity": self.entity, "detail": self.detail}


@dataclass(frozen=True)
class InvariantReport:
    """Every violation found, and the checks that were run."""

    checks: tuple[str, ...]
    violations: tuple[Violation, ...]

    @property
    def holds(self) -> bool:
        return not self.violations

    def to_dict(self) -> dict[str, Any]:
        return {
            "checks": list(self.checks),
            "violations": [item.to_dict() for item in self.violations],
            "count": len(self.violations),
            "holds": self.holds,
        }


CHECKS: tuple[tuple[str, str], ...] = (
    (
        "assessment_total_matches_parts",
        """
        SELECT a.id AS entity,
               a.total_cents || ' != ' || (a.duty_cents + a.tax_cents + a.fees_cents) AS detail
          FROM assessments a
         WHERE a.total_cents <> a.duty_cents + a.tax_cents + a.fees_cents
        """,
    ),
    (
        "allocation_within_payment",
        """
        SELECT p.id AS entity,
               'allocated ' || COALESCE(SUM(pa.amount_cents), 0) || ' of ' || p.amount_cents AS detail
          FROM payments p
          JOIN payment_allocations pa ON pa.payment_id = p.id
         GROUP BY p.id
        HAVING COALESCE(SUM(pa.amount_cents), 0) > p.amount_cents
        """,
    ),
    (
        "allocation_within_assessment",
        """
        SELECT a.id AS entity,
               'allocated ' || COALESCE(SUM(pa.amount_cents), 0) || ' of ' || a.total_cents AS detail
          FROM assessments a
          JOIN payment_allocations pa ON pa.assessment_id = a.id
         GROUP BY a.id
        HAVING COALESCE(SUM(pa.amount_cents), 0) > a.total_cents
        """,
    ),
    (
        "no_allocation_on_a_voided_charge",
        """
        SELECT pa.assessment_id AS entity,
               'allocation ' || pa.id || ' sits on a void assessment' AS detail
          FROM payment_allocations pa
          JOIN assessments a ON a.id = pa.assessment_id
         WHERE a.state = 'void'
        """,
    ),
    (
        "no_reversed_payment_still_allocated",
        """
        SELECT pa.payment_id AS entity,
               'reversed payment still holds allocation ' || pa.id AS detail
          FROM payment_allocations pa
          JOIN payments p ON p.id = pa.payment_id
         WHERE p.reversed_at IS NOT NULL
        """,
    ),
    (
        "open_deferrals_within_the_bond",
        """
        SELECT b.id AS entity,
               'open deferrals ' || COALESCE(SUM(d.amount_cents), 0) || ' of used ' || b.used_cents AS detail
          FROM bonds b
          JOIN bond_deferrals d ON d.bond_id = b.id AND d.released_at IS NULL
         GROUP BY b.id
        HAVING COALESCE(SUM(d.amount_cents), 0) > b.used_cents
        """,
    ),
    (
        "statement_agrees_with_aging",
        """
        WITH charges AS (
            SELECT d.trader_id AS trader_id, SUM(a.total_cents) AS cents
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.state = 'final' AND d.state <> 'void'
             GROUP BY d.trader_id
        ), receipts AS (
            SELECT trader_id, SUM(amount_cents) AS cents
              FROM payments
             WHERE reversed_at IS NULL
             GROUP BY trader_id
        ), refunds AS (
            SELECT trader_id, SUM(amount_cents) AS cents
              FROM refund_claims
             WHERE state = 'paid'
             GROUP BY trader_id
        ), offs AS (
            SELECT trader_id, SUM(amount_cents - recovered_cents) AS cents
              FROM write_offs
             GROUP BY trader_id
        ), outstanding AS (
            SELECT d.trader_id AS trader_id,
                   SUM(a.total_cents
                       - COALESCE((SELECT SUM(pa.amount_cents) FROM payment_allocations pa
                                    WHERE pa.assessment_id = a.id), 0)
                       - COALESCE((SELECT SUM(rc.amount_cents) FROM refund_claims rc
                                    WHERE rc.assessment_id = a.id AND rc.state = 'paid'), 0)
                       - COALESCE((SELECT SUM(wo.amount_cents - wo.recovered_cents)
                                     FROM write_offs wo
                                    WHERE wo.assessment_id = a.id), 0)) AS cents
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.state = 'final' AND d.state <> 'void'
             GROUP BY d.trader_id
        ), held AS (
            SELECT p.trader_id AS trader_id,
                   SUM(p.amount_cents)
                   - COALESCE((SELECT SUM(pa.amount_cents)
                                 FROM payment_allocations pa
                                 JOIN payments ap ON ap.id = pa.payment_id
                                WHERE ap.trader_id = p.trader_id AND ap.reversed_at IS NULL), 0) AS cents
              FROM payments p
             WHERE p.reversed_at IS NULL
             GROUP BY p.trader_id
        )
        SELECT t.id AS entity,
               'statement '
               || (COALESCE(c.cents, 0) - COALESCE(r.cents, 0) - COALESCE(f.cents, 0)
                   - COALESCE(w.cents, 0))
               || ' vs outstanding less credit '
               || (COALESCE(o.cents, 0) - COALESCE(h.cents, 0)) AS detail
          FROM traders t
          LEFT JOIN charges c     ON c.trader_id = t.id
          LEFT JOIN receipts r    ON r.trader_id = t.id
          LEFT JOIN refunds f     ON f.trader_id = t.id
          LEFT JOIN offs w        ON w.trader_id = t.id
          LEFT JOIN outstanding o ON o.trader_id = t.id
          LEFT JOIN held h        ON h.trader_id = t.id
         WHERE (COALESCE(c.cents, 0) - COALESCE(r.cents, 0) - COALESCE(f.cents, 0)
                - COALESCE(w.cents, 0))
               <> (COALESCE(o.cents, 0) - COALESCE(h.cents, 0))
        """,
    ),
    (
        "credit_refund_within_what_is_held",
        """
        SELECT t.id AS entity,
               'gave back ' || COALESCE(g.cents, 0) || ' while holding '
               || (COALESCE(h.cents, 0) - COALESCE(a.cents, 0)) AS detail
          FROM traders t
          LEFT JOIN (SELECT trader_id, SUM(amount_cents) AS cents FROM credit_refunds
                      GROUP BY trader_id) g ON g.trader_id = t.id
          LEFT JOIN (SELECT trader_id, SUM(amount_cents) AS cents FROM payments
                      WHERE reversed_at IS NULL GROUP BY trader_id) h ON h.trader_id = t.id
          LEFT JOIN (SELECT ap.trader_id AS trader_id, SUM(pa.amount_cents) AS cents
                       FROM payment_allocations pa
                       JOIN payments ap ON ap.id = pa.payment_id
                      WHERE ap.reversed_at IS NULL
                      GROUP BY ap.trader_id) a ON a.trader_id = t.id
         WHERE COALESCE(g.cents, 0) > (COALESCE(h.cents, 0) - COALESCE(a.cents, 0))
        """,
    ),
    (
        "write_off_within_the_balance",
        """
        SELECT wo.assessment_id AS entity,
               'written off ' || SUM(wo.amount_cents) || ' of '
               || MAX(a.total_cents) AS detail
          FROM write_offs wo
          JOIN assessments a ON a.id = wo.assessment_id
         GROUP BY wo.assessment_id
        HAVING SUM(wo.amount_cents) > MAX(a.total_cents)
        """,
    ),
    (
        "refund_within_what_was_collected",
        """
        SELECT rc.id AS entity,
               'refund ' || rc.amount_cents || ' against collected '
               || COALESCE((SELECT SUM(pa.amount_cents) FROM payment_allocations pa
                             WHERE pa.assessment_id = rc.assessment_id), 0) AS detail
          FROM refund_claims rc
         WHERE rc.amount_cents > COALESCE(
                 (SELECT SUM(pa.amount_cents) FROM payment_allocations pa
                   WHERE pa.assessment_id = rc.assessment_id), 0)
        """,
    ),
)


def check(session: Session) -> InvariantReport:
    """Run every identity against one session's database."""
    violations: list[Violation] = []
    for name, sql in CHECKS:
        for row in session.query(sql):
            violations.append(
                Violation(check=name, entity=text_of(row, "entity"), detail=text_of(row, "detail"))
            )
    return InvariantReport(checks=tuple(name for name, _ in CHECKS), violations=tuple(violations))
