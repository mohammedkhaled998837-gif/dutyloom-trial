"""The aggregate queries over assessments: totals, and the shape of a settlement.

Split out of ``assessments_repo`` when that module reached the size where a reviewer stops
holding it in one sitting. Nothing here writes: each method answers a question that spans
many assessments - duty by heading, duty by program, the months a ledger has, and the day
each charge was covered - and they share the same habit of reading a window of lodgement
and grouping in SQL rather than in Python.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import format_instant
from dutyloom.spec.assessments import (
    HeadingTotals,
    LicenceTotals,
    MonthTotals,
    OriginTotals,
    ProgramTotals,
    QuotaTotals,
)
from dutyloom.spec.common import Row
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail


class AssessmentTotalsQueries:
    """The read-only totals, mixed into ``AssessmentsRepo``.

    ``session`` comes from the repo that owns this mixin; it is declared here for the type
    checker and for a reader who opens this file first.
    """

    session: Session

    def monthly_totals(self, *, limit: int | None = None) -> list[MonthTotals]:
        """Assessed money by the month the declaration was lodged.

        Every month on the book by default: a revenue report read off the newest page of months
        is a revenue report of the newest page of months.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT substr(d.lodged_at, 1, 7)  AS month,
                   COUNT(DISTINCT d.id)       AS declarations,
                   SUM(a.customs_value_cents) AS value_cents,
                   SUM(a.duty_cents)          AS duty_cents,
                   SUM(a.tax_cents)           AS tax_cents,
                   SUM(a.fees_cents)          AS fees_cents
              FROM assessments a
              JOIN declarations d ON d.id = a.declaration_id
             WHERE a.state = 'final' AND d.state <> 'void' AND d.lodged_at IS NOT NULL
             GROUP BY month
             ORDER BY month DESC
             {tail}
            """,
            tuple(tail_params),
        )
        return [MonthTotals.from_row(row) for row in rows]

    def heading_totals(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 100,
    ) -> list[HeadingTotals]:
        """Duty by tariff heading, over an optional window of lodgement.

        ``limit=None`` groups the whole window: a heading trend that read a page of headings
        would draw a chart of whichever headings happened to be busiest.
        """
        clauses = ["a.state = 'final'", "d.state <> 'void'"]
        params: list[object] = []
        if since is not None:
            clauses.append("d.lodged_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("d.lodged_at <= ?")
            params.append(format_instant(until))
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT al.heading_code                 AS heading_code,
                   COALESCE(MAX(h.description), '') AS description,
                   COUNT(DISTINCT d.id)            AS declarations,
                   COUNT(al.id)                    AS lines,
                   SUM(al.customs_value_cents)     AS value_cents,
                   SUM(al.duty_cents)              AS duty_cents,
                   SUM(al.tax_cents)               AS tax_cents
              FROM assessment_lines al
              JOIN assessments a        ON a.id = al.assessment_id
              LEFT JOIN headings h      ON h.code = al.heading_code
              JOIN declarations d       ON d.id = a.declaration_id
             WHERE {" AND ".join(clauses)}
             GROUP BY al.heading_code
             ORDER BY duty_cents DESC
             {tail}
            """,
            (*params, *tail_params),
        )
        return [HeadingTotals.from_row(row) for row in rows]

    def quota_totals(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 100,
    ) -> list[QuotaTotals]:
        """Duty cleared under each tariff quota, over an optional window of lodgement.

        A quota is a ceiling on a reduced rate, so the duty under it is the money the rate
        saved - and the quantity beside it is how much of the ceiling that money cost. Lines
        that claimed no quota are left out: they are the heading's ordinary rate and belong in
        the heading report, not in a list of quotas.
        """
        clauses = ["a.state = 'final'", "d.state <> 'void'", "al.quota_id IS NOT NULL"]
        params: list[object] = []
        if since is not None:
            clauses.append("d.lodged_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("d.lodged_at <= ?")
            params.append(format_instant(until))
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT al.quota_id                        AS quota_id,
                   COALESCE(MAX(al.heading_code), '') AS heading_code,
                   COUNT(DISTINCT d.id)               AS declarations,
                   COUNT(al.id)                       AS lines,
                   SUM(al.quota_quantity_milli)       AS quantity_milli,
                   SUM(al.customs_value_cents)        AS value_cents,
                   SUM(al.duty_cents)                 AS duty_cents,
                   SUM(al.tax_cents)                  AS tax_cents
              FROM assessment_lines al
              JOIN assessments a   ON a.id = al.assessment_id
              JOIN declarations d  ON d.id = a.declaration_id
             WHERE {" AND ".join(clauses)}
             GROUP BY al.quota_id
             ORDER BY duty_cents DESC
             {tail}
            """,
            (*params, *tail_params),
        )
        return [QuotaTotals.from_row(row) for row in rows]

    def licence_totals(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 100,
    ) -> list[LicenceTotals]:
        """Duty cleared under each import licence, over an optional window of lodgement.

        A licence is what makes a restricted heading clearable at all, so the duty carried
        under one is the measure of what the licence is worth to the trader - and of what
        stops if the authority declines to renew it. Lines lodged without a licence reference
        are grouped under an empty reference so the report never silently loses them.
        """
        clauses = ["a.state = 'final'", "d.state <> 'void'"]
        params: list[object] = []
        if since is not None:
            clauses.append("d.lodged_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("d.lodged_at <= ?")
            params.append(format_instant(until))
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT COALESCE(al.licence_ref, '')       AS licence_ref,
                   COALESCE(MAX(t.code), '')          AS trader_code,
                   COUNT(DISTINCT d.id)               AS declarations,
                   COUNT(al.id)                       AS lines,
                   SUM(al.customs_value_cents)        AS value_cents,
                   SUM(al.duty_cents)                 AS duty_cents,
                   SUM(al.tax_cents)                  AS tax_cents
              FROM assessment_lines al
              JOIN assessments a   ON a.id = al.assessment_id
              JOIN declarations d  ON d.id = a.declaration_id
              LEFT JOIN traders t  ON t.id = d.trader_id
             WHERE {" AND ".join(clauses)}
             GROUP BY COALESCE(al.licence_ref, '')
             ORDER BY duty_cents DESC
             {tail}
            """,
            (*params, *tail_params),
        )
        return [LicenceTotals.from_row(row) for row in rows]

    def origin_totals(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 100,
    ) -> list[OriginTotals]:
        """Duty by country of origin, over an optional window of lodgement.

        ``preferred_lines`` counts the lines that claimed a preference program, so a row where
        the share of preferred lines is high and the duty is still high is the row worth
        reading: the goods came from a country with an agreement and the claim was never made.
        """
        clauses = ["a.state = 'final'", "d.state <> 'void'"]
        params: list[object] = []
        if since is not None:
            clauses.append("d.lodged_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("d.lodged_at <= ?")
            params.append(format_instant(until))
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT dl.origin_country                AS origin_country,
                   COUNT(DISTINCT d.id)             AS declarations,
                   COUNT(al.id)                     AS lines,
                   SUM(al.customs_value_cents)      AS value_cents,
                   SUM(al.duty_cents)               AS duty_cents,
                   SUM(al.tax_cents)                AS tax_cents,
                   SUM(CASE WHEN dl.preference_program_id IS NOT NULL THEN 1 ELSE 0 END) AS preferred_lines
              FROM assessment_lines al
              JOIN declaration_lines dl ON dl.id = al.declaration_line_id
              JOIN assessments a   ON a.id = al.assessment_id
              JOIN declarations d  ON d.id = a.declaration_id
             WHERE {" AND ".join(clauses)}
             GROUP BY dl.origin_country
             ORDER BY duty_cents DESC
             {tail}
            """,
            (*params, *tail_params),
        )
        return [OriginTotals.from_row(row) for row in rows]

    def program_totals(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = 100,
    ) -> list[ProgramTotals]:
        """Duty by preference program over a window, every registered program listed.

        The claims are aggregated first and the register is joined to that result, not the
        other way round: a program nobody claimed still gets a row, at zero and undated,
        because the row worth reading is the reduced rate that sat unused. A claim counts
        only when its assessment is final and its declaration was lodged inside the window,
        so an amended version is never counted twice and a voided declaration never at all.
        """
        clauses = ["a.state = 'final'", "d.state <> 'void'"]
        params: list[object] = []
        if since is not None:
            clauses.append("d.lodged_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("d.lodged_at <= ?")
            params.append(format_instant(until))
        rows = self.session.query(
            f"""
            WITH claims AS (
                SELECT dl.preference_program_id      AS program_id,
                       COUNT(DISTINCT d.id)          AS declarations,
                       COUNT(al.id)                  AS lines,
                       SUM(al.customs_value_cents)   AS value_cents,
                       SUM(al.duty_cents)            AS duty_cents,
                       MAX(d.lodged_at)              AS last_claimed_at
                  FROM declaration_lines dl
                  JOIN assessment_lines al ON al.declaration_line_id = dl.id
                  JOIN assessments a       ON a.id = al.assessment_id
                  JOIN declarations d      ON d.id = a.declaration_id
                 WHERE {" AND ".join(clauses)}
                   AND dl.preference_program_id IS NOT NULL
                 GROUP BY dl.preference_program_id
            )
            SELECT p.code                                          AS code,
                   p.name                                          AS name,
                   p.agreement                                     AS agreement,
                   COALESCE(c.declarations, 0)                     AS declarations,
                   COALESCE(c.lines, 0)                            AS lines,
                   COALESCE(c.value_cents, 0)                      AS value_cents,
                   COALESCE(c.duty_cents, 0)                       AS duty_cents,
                   c.last_claimed_at                               AS last_claimed_at
              FROM preference_programs p
              LEFT JOIN claims c ON c.program_id = p.id
             ORDER BY duty_cents DESC, p.code ASC
             LIMIT ?
            """,
            (*params, limit),
        )
        return [ProgramTotals.from_row(row) for row in rows]

    def settlement_rows(self, *, since: datetime | None = None, until: datetime | None = None) -> list[Row]:
        """Every final assessment with the day it was raised and the day it was covered.

        ``covered_at`` is the instant of the allocation that brought the running total up
        to the assessment's own total, not the instant of the last payment against it: a
        declaration paid in three instalments is covered when the third one lands, and a
        declaration overpaid on the first payment is covered then, once.

        A window narrows on ``created_at``, which is when the charge was raised, so the
        report answers "how did the charges raised this month get paid" rather than
        "what was paid this month".
        """
        clauses = ["a.state = 'final'", "d.state <> 'void'"]
        params: list[object] = []
        if since is not None:
            clauses.append("a.created_at >= ?")
            params.append(format_instant(since))
        if until is not None:
            clauses.append("a.created_at <= ?")
            params.append(format_instant(until))
        return self.session.query(
            f"""
            WITH running AS (
                SELECT pa.assessment_id               AS assessment_id,
                       pa.created_at                  AS paid_at,
                       SUM(pa.amount_cents) OVER (
                           PARTITION BY pa.assessment_id
                           ORDER BY pa.created_at, pa.id
                       )                              AS covered_cents
                  FROM payment_allocations pa
            )
            SELECT a.id                             AS assessment_id,
                   d.trader_id                      AS trader_id,
                   a.created_at                     AS raised_at,
                   a.total_cents                    AS total_cents,
                   COALESCE(SUM(pa.amount_cents), 0) AS allocated_cents,
                   MIN(CASE WHEN running.covered_cents >= a.total_cents
                            THEN running.paid_at END) AS covered_at
              FROM assessments a
              JOIN declarations d      ON d.id = a.declaration_id
              LEFT JOIN payment_allocations pa ON pa.assessment_id = a.id
              LEFT JOIN running        ON running.assessment_id = a.id
             WHERE {" AND ".join(clauses)}
             GROUP BY a.id, d.trader_id, a.created_at, a.total_cents
             ORDER BY a.created_at
            """,
            tuple(params),
        )
