"""Persistence for assessments and their lines.

Versions are allocated inside the transaction that writes them: the next version
is ``MAX(version) + 1`` for the declaration, so two concurrent amendments cannot
both claim version 2. Superseding is a single UPDATE that also points the old
row at its replacement, which keeps the chain readable from either end.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.spec.assessments import (
    Assessment,
    AssessmentLine,
    AssessmentTotals,
)
from dutyloom.spec.common import int_of, text_of
from dutyloom.spec.enums import AssessmentState
from dutyloom.store.assessment_totals import ALLOCATIONS, IN_FORCE, AssessmentTotalsQueries, charge_window
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail, require_window

_ASSESSMENT_COLUMNS = (
    "id, declaration_id, version, state, customs_value_cents, duty_cents, tax_cents, "
    "fees_cents, total_cents, superseded_by, created_at"
)
_LINE_COLUMNS = (
    "id, assessment_id, declaration_line_id, heading_code, description, quantity_milli, "
    "customs_value_cents, duty_cents, tax_cents, basis, rate_bp, quota_quantity_milli, "
    "quota_id, note, licence_ref"
)


@dataclass(frozen=True)
class AssessmentLineDraft:
    """One computed line, ready to persist."""

    declaration_line_id: str
    heading_code: str
    description: str
    quantity_milli: int
    customs_value_cents: int
    duty_cents: int
    tax_cents: int
    basis: str
    rate_bp: int
    quota_quantity_milli: int = 0
    quota_id: str | None = None
    note: str | None = None
    licence_ref: str | None = None


# One definition of what an assessment still owes: the total, less what payments
# have allocated to it, less what has been
# written off as uncollectible. Every reader of
# a balance goes through this string or through the helper that wraps it.
REMAINING_CENTS = """
    (a.total_cents
     - COALESCE((SELECT SUM(pa.amount_cents) FROM payment_allocations pa
                  WHERE pa.assessment_id = a.id), 0)
     - COALESCE((SELECT SUM(wo.amount_cents - wo.recovered_cents) FROM write_offs wo
                  WHERE wo.assessment_id = a.id AND wo.restored_at IS NULL), 0))
"""


@dataclass(frozen=True)
class HeadingDuty:
    """What one heading was charged between two instants, and on how many declarations."""

    heading: str
    duty: Money
    lines: int
    declarations: int


class AssessmentsRepo(AssessmentTotalsQueries):
    """Reads and writes the ``assessments`` and ``assessment_lines`` tables."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        declaration_id: str,
        totals: AssessmentTotals,
        lines: list[AssessmentLineDraft],
        *,
        state: AssessmentState,
        at: datetime | None = None,
    ) -> Assessment:
        version = self.session.count(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM assessments WHERE declaration_id = ?",
            (declaration_id,),
        )
        assessment_id = self.session.ids.new(EntityPrefix.ASSESSMENT)
        self.session.execute(
            """
            INSERT INTO assessments (id, declaration_id, version, state, customs_value_cents,
                                     duty_cents, tax_cents, fees_cents, total_cents, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assessment_id,
                declaration_id,
                version,
                state.value,
                totals.customs_value.cents,
                totals.duty.cents,
                totals.tax.cents,
                totals.fees.cents,
                totals.total.cents,
                format_instant(at or self.session.clock.now()),
            ),
        )
        for line in lines:
            line_id = self.session.ids.new(EntityPrefix.ASSESSMENT_LINE)
            self.session.execute(
                """
                INSERT INTO assessment_lines (id, assessment_id, declaration_line_id,
                                              heading_code, description, quantity_milli,
                                              customs_value_cents, duty_cents, tax_cents, basis,
                                              rate_bp, quota_quantity_milli, quota_id, note,
                                              licence_ref)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    line_id,
                    assessment_id,
                    line.declaration_line_id,
                    line.heading_code,
                    line.description,
                    line.quantity_milli,
                    line.customs_value_cents,
                    line.duty_cents,
                    line.tax_cents,
                    line.basis,
                    line.rate_bp,
                    line.quota_quantity_milli,
                    line.quota_id,
                    line.note,
                    line.licence_ref,
                ),
            )
        self.session.record(
            "assessment",
            assessment_id,
            "create",
            {
                "declaration_id": declaration_id,
                "version": version,
                "total_cents": totals.total.cents,
                "lines": len(lines),
            },
        )
        return self.get(assessment_id)

    def get(self, assessment_id: str) -> Assessment:
        row = self.session.query_one(
            f"SELECT {_ASSESSMENT_COLUMNS} FROM assessments WHERE id = ?", (assessment_id,)
        )
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "assessment not found", details={"id": assessment_id})
        return Assessment.from_row(row)

    def current_for_declaration(self, declaration_id: str) -> Assessment | None:
        row = self.session.query_one(
            f"""
            SELECT {_ASSESSMENT_COLUMNS}
              FROM assessments
             WHERE declaration_id = ? AND state IN ('draft', 'final')
             ORDER BY version DESC
             LIMIT 1
            """,
            (declaration_id,),
        )
        return Assessment.from_row(row) if row is not None else None

    def latest_for_declaration(self, declaration_id: str) -> Assessment | None:
        row = self.session.query_one(
            f"""
            SELECT {_ASSESSMENT_COLUMNS}
              FROM assessments
             WHERE declaration_id = ?
             ORDER BY version DESC
             LIMIT 1
            """,
            (declaration_id,),
        )
        return Assessment.from_row(row) if row is not None else None

    def versions(self, declaration_id: str) -> list[Assessment]:
        rows = self.session.query(
            f"SELECT {_ASSESSMENT_COLUMNS} FROM assessments WHERE declaration_id = ? ORDER BY version",
            (declaration_id,),
        )
        return [Assessment.from_row(row) for row in rows]

    def versions_for_trader(self, trader_id: str) -> list[Assessment]:
        """Every assessment ever issued against a trader, oldest first."""
        rows = self.session.query(
            """
            SELECT a.id, a.declaration_id, a.version, a.state, a.customs_value_cents,
                   a.duty_cents, a.tax_cents, a.fees_cents, a.total_cents, a.superseded_by,
                   a.created_at
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE d.trader_id = ?
             ORDER BY a.created_at, a.version
            """,
            (trader_id,),
        )
        return [Assessment.from_row(row) for row in rows]

    def finalised_in_window(
        self,
        *,
        start: datetime,
        end: datetime,
        trader_id: str | None = None,
        limit: int | None = None,
    ) -> list[Assessment]:
        """Charges lodged in the window that were still in force at its end."""
        require_window(start, end)
        clauses, params = charge_window(start, end)
        sql = (
            "SELECT a.id, a.declaration_id, a.version, a.state, a.customs_value_cents, "
            "a.duty_cents, a.tax_cents, a.fees_cents, a.total_cents, a.superseded_by, a.created_at "
            "FROM assessments a JOIN declarations d ON d.id = a.declaration_id "
            f"WHERE {' AND '.join(clauses)}"
        )
        if trader_id is not None:
            sql += " AND d.trader_id = ?"
            params.append(trader_id)
        tail, tail_params = limit_tail(limit)
        sql += f" ORDER BY a.created_at ASC {tail}"
        params.extend(tail_params)
        return [Assessment.from_row(row) for row in self.session.query(sql, tuple(params))]

    def supersede(self, assessment_id: str, replacement_id: str) -> None:
        current = self.get(assessment_id)
        if current.state is AssessmentState.SUPERSEDED:
            return
        self.session.execute(
            "UPDATE assessments SET state = ?, superseded_by = ? WHERE id = ?",
            (AssessmentState.SUPERSEDED.value, replacement_id, assessment_id),
        )
        self.session.record(
            "assessment",
            assessment_id,
            "transition",
            {"from": current.state.value, "to": "superseded", "replacement": replacement_id},
        )

    def mark_void(self, assessment_id: str) -> Assessment:
        """Void an assessment, so it stops being owed.

        Used when a declaration is voided: the charge was never due, and leaving a
        final assessment behind would keep it in aging, in the forecast and in the
        month-close outstanding line forever.
        """
        current = self.get(assessment_id)
        if current.state is AssessmentState.VOID:
            return current
        self.session.execute(
            "UPDATE assessments SET state = ? WHERE id = ?",
            (AssessmentState.VOID.value, assessment_id),
        )
        self.session.record(
            "assessment", assessment_id, "transition", {"from": current.state.value, "to": "void"}
        )
        return self.get(assessment_id)

    def mark_final(self, assessment_id: str) -> Assessment:
        current = self.get(assessment_id)
        if current.state is AssessmentState.FINAL:
            return current
        self.session.execute(
            "UPDATE assessments SET state = ? WHERE id = ?",
            (AssessmentState.FINAL.value, assessment_id),
        )
        self.session.record(
            "assessment", assessment_id, "transition", {"from": current.state.value, "to": "final"}
        )
        return self.get(assessment_id)

    def lines(self, assessment_id: str) -> list[AssessmentLine]:
        rows = self.session.query(
            f"SELECT {_LINE_COLUMNS} FROM assessment_lines WHERE assessment_id = ? ORDER BY id",
            (assessment_id,),
        )
        return [AssessmentLine.from_row(row) for row in rows]

    def move_allocations(self, from_id: str, to_id: str, cap_cents: int) -> int:
        """Carry payments from a superseded assessment to its replacement.

        Returns the cents that could not be carried because the new assessment is
        smaller. Rows are trimmed or removed rather than rewritten in place, so
        the payment's unallocated balance grows back automatically.
        """
        rows = self.session.query(
            "SELECT id, payment_id, amount_cents FROM payment_allocations "
            "WHERE assessment_id = ? ORDER BY created_at, id",
            (from_id,),
        )
        remaining = max(0, cap_cents)
        for row in rows:
            amount = int(row["amount_cents"])
            if remaining <= 0:
                self.session.execute("DELETE FROM payment_allocations WHERE id = ?", (text_of(row, "id"),))
                continue
            applied = min(amount, remaining)
            remaining -= applied
            if applied == amount:
                self.session.execute(
                    "UPDATE payment_allocations SET assessment_id = ? WHERE id = ?",
                    (to_id, text_of(row, "id")),
                )
            else:
                self.session.execute(
                    "UPDATE payment_allocations SET assessment_id = ?, amount_cents = ? WHERE id = ?",
                    (to_id, applied, text_of(row, "id")),
                )
        self.session.record(
            "assessment",
            to_id,
            "update",
            {
                "carried_from": from_id,
                "carried_cents": cap_cents - remaining,
                "prior_allocations": [
                    {"payment": row["payment_id"], "amount": row["amount_cents"]} for row in rows
                ],
            },
        )
        return remaining

    def remaining_cents(self, assessment_id: str) -> int:
        """What is still owed on one assessment, by the same rule as the listing."""
        rows = self.session.query(
            f"""
            SELECT {REMAINING_CENTS} AS remaining
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.id = ?
            """,
            (assessment_id,),
        )
        if not rows:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no assessment with that id",
                details={"id": assessment_id},
            )
        return max(0, int(rows[0]["remaining"]))

    def duty_by_heading_in_window(
        self, *, start: datetime, end: datetime, trader_id: str | None = None
    ) -> list[HeadingDuty]:
        """What each heading was charged between two instants, the biggest charge first.

        The day book answers "what did the day cost the trader"; this answers "which heading cost it",
        which is the question a broker asks when a lodgement came out higher than the quote. Only
        current assessments count: a superseded version was replaced by the charge that stands.
        """
        require_window(start, end)
        clauses, params = charge_window(start, end)
        rows = self.session.query(
            f"""
            SELECT al.heading_code        AS heading,
                   SUM(al.duty_cents)     AS duty_cents,
                   COUNT(*)               AS lines,
                   COUNT(DISTINCT a.declaration_id) AS declarations
              FROM assessment_lines al
              JOIN assessments a ON a.id = al.assessment_id
              JOIN declarations d ON d.id = a.declaration_id
             WHERE {" AND ".join(clauses)}
               AND (? IS NULL OR d.trader_id = ?)
             GROUP BY al.heading_code
             ORDER BY duty_cents DESC, heading
            """,
            (*params, trader_id, trader_id),
        )
        return [
            HeadingDuty(
                heading=text_of(row, "heading"),
                duty=Money(int_of(row, "duty_cents")),
                lines=int_of(row, "lines"),
                declarations=int_of(row, "declarations"),
            )
            for row in rows
        ]

    def created_in_window(
        self,
        *,
        start: datetime,
        end: datetime,
        trader_id: str | None = None,
    ) -> list[Assessment]:
        """The same charges used by the month close."""
        return self.finalised_in_window(start=start, end=end, trader_id=trader_id)

    def allocated_total(self, assessment_id: str) -> int:
        """Cents already allocated to this assessment by payments."""
        return self.session.count(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM payment_allocations WHERE assessment_id = ?",
            (assessment_id,),
        )

    def written_off(self, trader_id: str | None = None) -> list[Assessment]:
        """Final assessments with a write-off on them, oldest first.

        Kept apart from :meth:`outstanding` on purpose: a report that chases money must
        not see these, and a report that explains an abandonment must.
        """
        params: list[object] = []
        clause = ""
        if trader_id:
            clause = "AND d.trader_id = ?"
            params.append(trader_id)
        rows = self.session.query(
            f"""
            SELECT a.id, a.declaration_id, a.version, a.state, a.customs_value_cents,
                   a.duty_cents, a.tax_cents, a.fees_cents, a.total_cents, a.superseded_by,
                   a.created_at
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.state = 'final' AND d.state <> 'void'
               AND EXISTS (SELECT 1 FROM write_offs wo WHERE wo.assessment_id = a.id)
               {clause}
             ORDER BY a.created_at
            """,
            tuple(params),
        )
        return [Assessment.from_row(row) for row in rows]

    def balances_before(self, end: datetime, trader_id: str | None = None) -> dict[str, Money]:
        """Open amounts at the exclusive cutoff, dated by receipt and reversal.

        Reversal removes allocations. Their deletion events retain the released
        cents, with the original creation event as fallback on older files.
        """
        stamp = format_instant(end)
        rows = self.session.query(
            f"""
            WITH {ALLOCATIONS}, paid AS (
                SELECT charge, SUM(amount_cents) AS cents FROM allocations GROUP BY charge
            ), recoveries AS (
                SELECT entity_id, SUM(json_extract(payload, '$.amount_cents')) AS cents
                  FROM audit_events, cutoff
                 WHERE entity = 'write_off' AND action = 'recover'
                   AND COALESCE(json_extract(payload, '$.received_at'), at) < stop
                 GROUP BY entity_id
            ), abandoned AS (
                SELECT w.assessment_id, SUM(w.amount_cents - COALESCE(r.cents, 0)) AS cents
                  FROM write_offs w LEFT JOIN recoveries r ON r.entity_id = w.id, cutoff
                 WHERE w.written_at < stop AND (w.restored_at IS NULL OR w.restored_at >= stop)
                 GROUP BY w.assessment_id
            )
            SELECT a.id, a.total_cents, COALESCE(p.cents, 0) + COALESCE(w.cents, 0) AS settled
              FROM assessments a JOIN declarations d ON d.id = a.declaration_id
              LEFT JOIN paid p ON p.charge = a.id
              LEFT JOIN abandoned w ON w.assessment_id = a.id, cutoff
             WHERE {IN_FORCE} AND a.created_at < stop
               AND (? IS NULL OR d.trader_id = ?)
            """,
            (stamp, stamp, stamp, trader_id, trader_id),
        )
        return {
            text_of(row, "id"): Money(max(0, int(row["total_cents"]) - int(row["settled"]))) for row in rows
        }

    def outstanding_total(self, trader_id: str | None = None) -> Money:
        """What one trader owes in total, by the same rule the ageing report uses.

        Read through ``REMAINING_CENTS`` rather than by subtracting allocations in
        Python, so a credit ceiling and the outstanding list can never disagree about
        how much duty is still owed.
        """
        clause = ""
        params: list[object] = []
        if trader_id:
            clause = "AND d.trader_id = ?"
            params.append(trader_id)
        cents = self.session.count(
            f"""
            SELECT COALESCE(SUM(MAX(0, {REMAINING_CENTS})), 0)
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.state = 'final'
               AND d.state <> 'void'
               {clause}
            """,
            tuple(params),
        )
        return Money(cents)

    def lines_for_licence(self, licence_ref: str, *, limit: int | None = 100) -> list[dict[str, object]]:
        """Assessed lines lodged under one licence reference, newest first.

        The snapshot is what makes this answerable: the licence on an assessed line is the one
        it was lodged under, so a later edit to the declaration line cannot move the duty to
        another licence.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT al.id                   AS line_id,
                   al.heading_code         AS heading_code,
                   al.quantity_milli       AS quantity_milli,
                   al.duty_cents           AS duty_cents,
                   al.tax_cents            AS tax_cents,
                   a.created_at            AS assessed_at,
                   d.number                AS declaration,
                   d.state                 AS declaration_state
              FROM assessment_lines al
              JOIN assessments a   ON a.id = al.assessment_id
              JOIN declarations d  ON d.id = a.declaration_id
             WHERE al.licence_ref = ?
               AND a.superseded_by IS NULL
               AND d.state <> 'void'
             ORDER BY a.created_at DESC, al.rowid DESC
             {tail}
            """,
            (licence_ref, *tail_params),
        )
        return [dict(row) for row in rows]

    def outstanding(self, trader_id: str | None = None) -> list[Assessment]:
        """Final assessments with money still owed, oldest first.

        Exclude voids and charges covered by allocations and active write-offs.
        Paid refunds belong to the cash account and cannot reduce duty again.
        """
        params: list[object] = []
        clause = ""
        if trader_id:
            clause = "AND d.trader_id = ?"
            params.append(trader_id)
        rows = self.session.query(
            f"""
            SELECT a.id, a.declaration_id, a.version, a.state, a.customs_value_cents,
                   a.duty_cents, a.tax_cents, a.fees_cents, a.total_cents, a.superseded_by,
                   a.created_at
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.state = 'final'
               AND d.state <> 'void'
               AND {REMAINING_CENTS} > 0
               {clause}
             ORDER BY a.created_at
            """,
            tuple(params),
        )
        return [Assessment.from_row(row) for row in rows]
