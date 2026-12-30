"""Persistence for import licences."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.periods import DatePeriod
from dutyloom.spec.licences import Licence, LicenceDraft, duplicate_reference
from dutyloom.store.db import Session
from dutyloom.store.sql import like_pattern, limit_tail

_COLUMNS = (
    "id, trader_id, heading_id, authority, reference, valid_from, valid_to, notes, created_at, "
    "revoked_at, revoke_reason, renews_id"
)


class LicencesRepo:
    """Reads and writes the ``licences`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: LicenceDraft) -> Licence:
        """Record a licence, refusing one that overlaps a licence already held.

        Two licences for the same trader and heading covering the same day is not a second
        permission, it is an ambiguity: whichever one the lodgement reads decides whether the
        heading clears and at what authority, and the answer would depend on the order the rows
        came back. The refusal names the licence in the way, so the desk can revoke, extend or
        correct the one it meant.
        """
        clash = self.overlapping(draft.trader_id, draft.heading_id, draft.authority, draft.period)
        if clash is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                f"licence {clash.reference} already covers "
                f"{clash.period.start.isoformat()} to {clash.period.end.isoformat()} "
                "for this trader and heading",
                details={
                    "licence": clash.reference,
                    "valid_from": clash.period.start.isoformat(),
                    "valid_to": clash.period.end.isoformat(),
                },
            )
        licence_id = self.session.ids.new(EntityPrefix.LICENCE)
        try:
            self.session.execute(
                """
                INSERT INTO licences (id, trader_id, heading_id, authority, reference,
                                      valid_from, valid_to, notes, created_at, renews_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    licence_id,
                    draft.trader_id,
                    draft.heading_id,
                    draft.authority,
                    draft.reference,
                    draft.period.start.isoformat(),
                    draft.period.end.isoformat(),
                    draft.notes,
                    format_instant(self.session.clock.now()),
                    draft.renews_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            message = str(exc)
            if "UNIQUE" in message:
                raise duplicate_reference(draft.reference) from exc
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "the trader or heading for this licence does not exist",
                details={"error": message},
            ) from exc
        self.session.record(
            "licence",
            licence_id,
            "create",
            {"reference": draft.reference, "heading_id": draft.heading_id},
        )
        return self.get(licence_id)

    def get(self, licence_id: str) -> Licence:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM licences WHERE id = ?", (licence_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "licence not found", details={"id": licence_id})
        return Licence.from_row(row)

    def overlapping(self, trader_id: str, heading_id: str, authority: str, period: object) -> Licence | None:
        """A live licence from the same authority whose days touch the given period.

        Two bodies can each licence the same heading, and a desk may hold both; two licences from
        one authority covering the same day is an ambiguity, because whichever the lodgement reads
        decides the reference the line has to cite.
        """
        row = self.session.query_one(
            f"""
            SELECT {_COLUMNS}
              FROM licences
             WHERE trader_id = ? AND heading_id = ? AND authority = ? COLLATE NOCASE
               AND revoked_at IS NULL
               AND valid_from <= ? AND valid_to >= ?
             ORDER BY valid_from
             LIMIT 1
            """,
            (
                trader_id,
                heading_id,
                authority.strip(),
                period.end.isoformat(),  # type: ignore[attr-defined]
                period.start.isoformat(),  # type: ignore[attr-defined]
            ),
        )
        return Licence.from_row(row) if row is not None else None

    def find(self, trader_id: str, heading_id: str, reference: str) -> Licence | None:
        row = self.session.query_one(
            f"SELECT {_COLUMNS} FROM licences WHERE trader_id = ? AND heading_id = ? AND reference = ?",
            (trader_id, heading_id, reference),
        )
        return Licence.from_row(row) if row is not None else None

    def covers_open(self, licence: Licence) -> bool:
        """The reference, trader and heading together identify the permit."""
        return (
            self.session.query_one(
                """
            SELECT 1 FROM declaration_lines l JOIN declarations d ON d.id=l.declaration_id
            WHERE d.trader_id=? AND l.heading_id=? AND l.licence_ref=?
              AND d.state NOT IN ('released','void') LIMIT 1
        """,
                (licence.trader_id, licence.heading_id, licence.reference),
            )
            is not None
        )

    def valid_for(self, trader_id: str, heading_id: str, on_day: date) -> Licence | None:
        """A licence covering a heading on a day, if the trader holds one."""
        row = self.session.query_one(
            f"""
            SELECT {_COLUMNS}
              FROM licences
             WHERE trader_id = ? AND heading_id = ?
               AND valid_from <= ? AND valid_to >= ?
               AND revoked_at IS NULL
             ORDER BY valid_to DESC
             LIMIT 1
            """,
            (trader_id, heading_id, on_day.isoformat(), on_day.isoformat()),
        )
        return Licence.from_row(row) if row is not None else None

    def search(self, text: str, *, limit: int | None = 50) -> list[dict[str, object]]:
        """Licences whose reference, authority, heading code or trader code mention the text.

        A licence is quoted by its reference on the phone, and the desk needs the heading it
        covers, who holds it and whether it is good today. One query over the four things a
        caller might say, so the answer does not depend on which of them they happened to know.
        """
        needle = like_pattern(text.strip())
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT l.id            AS id,
                   l.reference     AS reference,
                   l.authority     AS authority,
                   l.valid_from    AS valid_from,
                   l.valid_to      AS valid_to,
                   l.revoked_at    AS revoked_at,
                   h.code          AS heading,
                   t.code          AS trader
              FROM licences l
              JOIN headings h ON h.id = l.heading_id
              JOIN traders t ON t.id = l.trader_id
             WHERE l.reference LIKE ? ESCAPE '\\'
                OR l.authority LIKE ? ESCAPE '\\'
                OR h.code LIKE ? ESCAPE '\\'
                OR t.code LIKE ? ESCAPE '\\'
             ORDER BY l.reference ASC
             {tail}
            """,
            (needle, needle, needle, needle, *tail_params),
        )
        return [dict(row) for row in rows]

    def revoke(self, licence_id: str, *, reason: str, at: datetime) -> Licence:
        """Record that the authority took the licence back, keeping the dates it had."""
        current = self.get(licence_id)
        self.session.execute(
            "UPDATE licences SET revoked_at = ?, revoke_reason = ? WHERE id = ?",
            (format_instant(at), reason, licence_id),
        )
        self.session.record(
            "licence", licence_id, "revoke", {"reference": current.reference, "reason": reason}
        )
        return self.get(licence_id)

    def set_period(self, licence_id: str, period: DatePeriod) -> Licence:
        """Move a licence's validity, recording what it was before."""
        current = self.get(licence_id)
        self.session.execute(
            "UPDATE licences SET valid_from = ?, valid_to = ? WHERE id = ?",
            (period.start.isoformat(), period.end.isoformat(), licence_id),
        )
        self.session.record(
            "licence",
            licence_id,
            "extend",
            {
                "from": current.period.end.isoformat(),
                "to": period.end.isoformat(),
            },
        )
        return self.get(licence_id)

    def expiring(self, *, on_or_before: date, include_revoked: bool = False) -> list[Licence]:
        """Licences whose last day is on or before a date, soonest first.

        A lapsed licence stops a restricted heading clearing, so the list that matters is the
        one ordered by the day it stops - not by the day it started.
        """
        clause = "" if include_revoked else "AND revoked_at IS NULL"
        rows = self.session.query(
            f"""
            SELECT {_COLUMNS} FROM licences
             WHERE valid_to <= ? {clause}
             ORDER BY valid_to
            """,
            (on_or_before.isoformat(),),
        )
        return [Licence.from_row(row) for row in rows]

    def all(self, trader_id: str | None = None, *, limit: int | None = 50) -> list[Licence]:
        """Licences, newest expiry first. ``limit=None`` reads every one of them.

        A licence list feeds headroom and lapsed-licence counts, so a caller that counts
        passes None: a page would report a trader as having fewer licences than they hold.
        """
        tail, tail_params = limit_tail(limit)
        if trader_id:
            rows = self.session.query(
                f"SELECT {_COLUMNS} FROM licences WHERE trader_id = ? ORDER BY valid_to DESC {tail}",
                (trader_id, *tail_params),
            )
        else:
            rows = self.session.query(
                f"SELECT {_COLUMNS} FROM licences ORDER BY valid_to DESC {tail}", tuple(tail_params)
            )
        return [Licence.from_row(row) for row in rows]
