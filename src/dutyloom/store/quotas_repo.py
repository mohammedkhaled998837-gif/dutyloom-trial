"""Persistence for tariff quotas, including the consumption write.

Consumption is the one place where a read and a write must not be separated:
the engine reads the remaining quantity, decides how much of a line fits, and
writes the new used quantity inside the same ``BEGIN IMMEDIATE`` transaction the
caller opened. The conditional ``UPDATE ... WHERE used_milli = ?`` guards
against a lost update if the same row is touched twice.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.periods import DatePeriod
from dutyloom.quantity import Quantity
from dutyloom.spec.common import int_of, text_of
from dutyloom.spec.enums import QuotaState
from dutyloom.spec.programs import Quota, QuotaDraft
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail, require_window

_COLUMNS = (
    "id, program_id, heading_id, period_start, period_end, limit_milli, used_milli, "
    "in_quota_bp, state, created_at, updated_at"
)


@dataclass(frozen=True)
class QuotaConsumption:
    """How much room one quota gave up between two instants, and to whom."""

    quota: str
    heading: str
    quantity: Quantity
    lines: int
    declarations: int

    def to_dict(self) -> dict[str, object]:
        return {
            "quota": self.quota,
            "heading": self.heading,
            "quantity": self.quantity.format(),
            "lines": self.lines,
            "declarations": self.declarations,
        }


@dataclass(frozen=True)
class QuotaFilter:
    """The filters a quota listing accepts."""

    heading_id: str | None = None
    program_id: str | None = None
    state: QuotaState | None = None
    on_day: date | None = None
    # None means every quota: a program's remaining quantity is a total, not a page.
    limit: int | None = 50
    offset: int = 0
    trader_id: str | None = None

    def conditions(self) -> tuple[str, list[object]]:
        """Count and list the same quotas, optionally for a trader's headings."""
        clauses: list[str] = []
        params: list[object] = []
        if self.trader_id is not None:
            clauses.append(
                "heading_id IN (SELECT dl.heading_id FROM declaration_lines dl "
                "JOIN declarations d ON d.id = dl.declaration_id "
                "WHERE d.trader_id = ? AND d.state <> 'void')"
            )
            params.append(self.trader_id)
        if self.heading_id:
            clauses.append("heading_id = ?")
            params.append(self.heading_id)
        if self.program_id:
            clauses.append("program_id = ?")
            params.append(self.program_id)
        if self.state is not None:
            clauses.append("state = ?")
            params.append(self.state.value)
        if self.on_day is not None:
            clauses.append("period_start <= ? AND period_end >= ?")
            params.extend([self.on_day.isoformat(), self.on_day.isoformat()])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return where, params


class QuotasRepo:
    """Reads and writes the ``quotas`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: QuotaDraft) -> Quota:
        quota_id = self.session.ids.new(EntityPrefix.QUOTA)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO quotas (id, program_id, heading_id, period_start, period_end,
                                limit_milli, used_milli, in_quota_bp, state, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (
                quota_id,
                draft.program_id,
                draft.heading_id,
                draft.period.start.isoformat(),
                draft.period.end.isoformat(),
                draft.limit_quantity.milli,
                draft.in_quota_rate.basis_points,
                QuotaState.OPEN.value,
                now,
                now,
            ),
        )
        self.session.record(
            "quota",
            quota_id,
            "create",
            {
                "heading_id": draft.heading_id,
                "limit": draft.limit_quantity.format(),
                "in_quota_rate": draft.in_quota_rate.format(),
            },
        )
        return self.get(quota_id)

    def get(self, quota_id: str) -> Quota:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM quotas WHERE id = ?", (quota_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "quota not found", details={"id": quota_id})
        return Quota.from_row(row)

    def open_for_heading(self, heading_id: str, on_day: date) -> Quota | None:
        """The open quota covering a heading on a day, newest period first."""
        row = self.session.query_one(
            f"""
            SELECT {_COLUMNS}
              FROM quotas
             WHERE heading_id = ?
               AND state = ?
               AND period_start <= ?
               AND period_end >= ?
             ORDER BY period_start DESC
             LIMIT 1
            """,
            (heading_id, QuotaState.OPEN.value, on_day.isoformat(), on_day.isoformat()),
        )
        return Quota.from_row(row) if row is not None else None

    def consume(self, quota_id: str, quantity: Quantity) -> Quota:
        """Add to the used quantity, refusing to exceed the limit."""
        current = self.get(quota_id)
        new_used = current.used_quantity.milli + quantity.milli
        if new_used > current.limit_quantity.milli:
            raise DutyloomError(
                ErrorCode.QUOTA_EXHAUSTED,
                "quota does not have that much quantity left",
                details={
                    "quota_id": quota_id,
                    "remaining": current.remaining().format(),
                    "requested": quantity.format(),
                },
            )
        new_state = (
            QuotaState.EXHAUSTED.value if new_used == current.limit_quantity.milli else QuotaState.OPEN.value
        )
        if current.state is QuotaState.CLOSED:
            new_state = QuotaState.CLOSED.value
        touched = self.session.execute(
            """
            UPDATE quotas
               SET used_milli = ?, state = ?, updated_at = ?
             WHERE id = ? AND used_milli = ?
            """,
            (
                new_used,
                new_state,
                format_instant(self.session.clock.now()),
                quota_id,
                current.used_quantity.milli,
            ),
        )
        if touched != 1:
            raise DutyloomError(
                ErrorCode.QUOTA_EXHAUSTED,
                "quota was consumed concurrently; retry the assessment",
                details={"quota_id": quota_id},
            )
        self.session.record(
            "quota",
            quota_id,
            "update",
            {"consumed": quantity.format(), "used": Quantity(new_used).format()},
        )
        return self.get(quota_id)

    def count(self, spec: QuotaFilter) -> int:
        """How many quotas the same filter matches, without reading them.

        A listing cut to a page still has to say how many rows there are; counting them in
        Python would mean reading every row to print a number.
        """
        where, params = spec.conditions()
        return self.session.count(f"SELECT COUNT(*) FROM quotas {where}", tuple(params))

    def all(self, spec: QuotaFilter) -> list[Quota]:
        where, params = spec.conditions()
        tail, tail_params = limit_tail(spec.limit, spec.offset)
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM quotas {where} ORDER BY period_start DESC {tail}",
            (*params, *tail_params),
        )
        return [Quota.from_row(row) for row in rows]

    def usage(self, quota_id: str, *, limit: int | None = None) -> list[dict[str, object]]:
        """The assessed lines that took room off a quota, newest first.

        A quota that is running out raises the question the utilisation report cannot answer:
        which declarations spent it. Reading the lines that carry the quota id answers that,
        and only current assessments count, because a superseded version already gave its room
        back.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT al.id                   AS line_id,
                   al.quota_quantity_milli AS quantity_milli,
                   al.duty_cents           AS duty_cents,
                   al.heading_code         AS heading_code,
                   a.id                    AS assessment_id,
                   a.created_at            AS assessed_at,
                   d.number                AS declaration,
                   d.state                 AS declaration_state,
                   t.code                  AS trader
              FROM assessment_lines al
              JOIN assessments a   ON a.id = al.assessment_id
              JOIN declarations d  ON d.id = a.declaration_id
              LEFT JOIN traders t  ON t.id = d.trader_id
             WHERE al.quota_id = ?
               AND a.superseded_by IS NULL
               AND d.state <> 'void'
             ORDER BY a.created_at DESC, al.rowid DESC
             {tail}
            """,
            (quota_id, *tail_params),
        )
        return [dict(row) for row in rows]

    def consumed_in_window(
        self, *, start: datetime, end: datetime, trader_id: str | None = None
    ) -> list[QuotaConsumption]:
        """What each quota gave up between two instants, per heading, biggest first.

        The day book asks how much room the desk spent today, and the answer is not the quota's used
        quantity: that is the running total since the period opened. The lines that carry the quota id
        are the movement, and only current assessments count - a superseded version already gave its
        room back, so counting it would spend the same quantity twice.
        """
        require_window(start, end)
        rows = self.session.query(
            """
            SELECT q.id                        AS quota,
                   h.code                      AS heading,
                   SUM(al.quota_quantity_milli) AS quantity_milli,
                   COUNT(*)                    AS lines,
                   COUNT(DISTINCT a.declaration_id) AS declarations
              FROM assessment_lines al
              JOIN assessments a   ON a.id = al.assessment_id
              JOIN quotas q        ON q.id = al.quota_id
              JOIN headings h ON h.id = q.heading_id
             WHERE al.quota_id IS NOT NULL
               AND a.created_at >= ?
               AND a.created_at < ?
               AND a.superseded_by IS NULL AND a.state = 'final'
               AND (? IS NULL OR a.declaration_id IN (SELECT id FROM declarations WHERE trader_id = ?))
             GROUP BY q.id, h.code
             ORDER BY quantity_milli DESC, heading
            """,
            (format_instant(start), format_instant(end), trader_id, trader_id),
        )
        return [
            QuotaConsumption(
                quota=text_of(row, "quota"),
                heading=text_of(row, "heading"),
                quantity=Quantity(int_of(row, "quantity_milli")),
                lines=int_of(row, "lines"),
                declarations=int_of(row, "declarations"),
            )
            for row in rows
        ]

    def release(self, quota_id: str, quantity: Quantity) -> Quota:
        """Give quantity back, never below zero.

        Used when the charge that consumed the quota is superseded or voided: the
        goods were not entered under this quota after all.
        """
        current = self.get(quota_id)
        new_used = max(0, current.used_quantity.milli - quantity.milli)
        state = (
            QuotaState.OPEN.value
            if new_used < current.limit_quantity.milli and current.state is QuotaState.EXHAUSTED
            else current.state.value
        )
        self.session.execute(
            "UPDATE quotas SET used_milli = ?, state = ?, updated_at = ? WHERE id = ?",
            (new_used, state, format_instant(self.session.clock.now()), quota_id),
        )
        self.session.record(
            "quota",
            quota_id,
            "update",
            {"released_milli": quantity.milli, "used_milli": new_used},
        )
        return self.get(quota_id)

    def reopen(self, quota_id: str) -> Quota:
        """Open a closed quota again; the caller has decided the period still covers today."""
        current = self.get(quota_id)
        state = (
            QuotaState.EXHAUSTED.value
            if current.used_quantity.milli >= current.limit_quantity.milli
            else QuotaState.OPEN.value
        )
        self.session.execute(
            "UPDATE quotas SET state = ?, updated_at = ? WHERE id = ?",
            (state, format_instant(self.session.clock.now()), quota_id),
        )
        self.session.record("quota", quota_id, "update", {"state": state})
        return self.get(quota_id)

    def set_period(self, quota_id: str, period: DatePeriod) -> Quota:
        """Move a quota's period, recording what it was."""
        current = self.get(quota_id)
        self.session.execute(
            "UPDATE quotas SET period_start = ?, period_end = ?, updated_at = ? WHERE id = ?",
            (
                period.start.isoformat(),
                period.end.isoformat(),
                format_instant(self.session.clock.now()),
                quota_id,
            ),
        )
        self.session.record(
            "quota",
            quota_id,
            "extend",
            {"from": current.period.end.isoformat(), "to": period.end.isoformat()},
        )
        return self.get(quota_id)

    def close(self, quota_id: str) -> Quota:
        current = self.get(quota_id)
        if current.state is QuotaState.CLOSED:
            return current
        self.session.execute(
            "UPDATE quotas SET state = ?, updated_at = ? WHERE id = ?",
            (QuotaState.CLOSED.value, format_instant(self.session.clock.now()), quota_id),
        )
        self.session.record("quota", quota_id, "transition", {"from": current.state.value, "to": "closed"})
        return self.get(quota_id)
