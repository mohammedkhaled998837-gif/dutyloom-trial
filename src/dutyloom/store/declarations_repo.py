"""Persistence for declarations and their lines."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, replace
from datetime import datetime

from dutyloom.clock import format_instant, parse_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.common import text_of
from dutyloom.spec.declarations import (
    Declaration,
    DeclarationDraft,
)
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.db import Session
from dutyloom.store.declaration_lines_repo import DeclarationLinesBook
from dutyloom.store.sql import like_pattern, limit_tail, require_window

_DECLARATION_COLUMNS = (
    "id, number, shipment_id, trader_id, state, currency, fx_rate_micro, freight_cents, "
    "insurance_cents, other_costs_cents, lodged_at, released_at, void_reason, notes, created_at, "
    "updated_at, held_at, hold_reason, resume_state"
)


@dataclass(frozen=True)
class DeclarationFilter:
    """The filters a declaration listing accepts."""

    trader_id: str | None = None
    shipment_id: str | None = None
    state: DeclarationState | None = None
    # None means every row: a figure that is added up must not be read off a page (docs/lessons.md).
    limit: int | None = 50
    offset: int = 0


class DeclarationsRepo(DeclarationLinesBook):
    """Reads and writes the ``declarations`` and ``declaration_lines`` tables."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: DeclarationDraft) -> Declaration:
        declaration_id = self.session.ids.new(EntityPrefix.DECLARATION)
        now = format_instant(self.session.clock.now())
        try:
            self.session.execute(
                """
                INSERT INTO declarations (id, number, shipment_id, trader_id, state, currency,
                                          fx_rate_micro, freight_cents, insurance_cents,
                                          other_costs_cents, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    declaration_id,
                    draft.number,
                    draft.shipment_id,
                    draft.trader_id,
                    DeclarationState.DRAFT.value,
                    draft.currency.strip().upper(),
                    draft.fx_rate_micro,
                    draft.freight.cents,
                    draft.insurance.cents,
                    draft.other_costs.cents,
                    draft.notes,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            message = str(exc)
            if "declarations.number" in message:
                raise DutyloomError(
                    ErrorCode.DUPLICATE_REFERENCE,
                    "a declaration with that number already exists",
                    details={"number": draft.number},
                ) from exc
            if "FOREIGN KEY" in message:
                raise DutyloomError(
                    ErrorCode.NOT_FOUND,
                    "the shipment for this declaration does not exist",
                    details={"shipment_id": draft.shipment_id},
                ) from exc
            raise DutyloomError(
                ErrorCode.DATABASE_CORRUPT, "declaration write rejected by the database"
            ) from exc
        self.session.record(
            "declaration",
            declaration_id,
            "create",
            {"number": draft.number, "currency": draft.currency.upper()},
        )
        return self.get(declaration_id)

    def get(self, declaration_id: str) -> Declaration:
        row = self.session.query_one(
            f"SELECT {_DECLARATION_COLUMNS} FROM declarations WHERE id = ?", (declaration_id,)
        )
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "declaration not found", details={"id": declaration_id})
        return Declaration.from_row(row)

    def find_by_number(self, number: str) -> Declaration | None:
        row = self.session.query_one(
            f"SELECT {_DECLARATION_COLUMNS} FROM declarations WHERE number = ?", (number,)
        )
        return Declaration.from_row(row) if row is not None else None

    def require_by_number(self, number: str) -> Declaration:
        """The declaration a caller named by number, or the refusal every door gives.

        The command helper, the drift report, the unallocation service and the document import
        each wrote this lookup and its refusal out again. The refusal belongs beside the lookup.
        """
        declaration = self.find_by_number(number.strip())
        if declaration is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no declaration with that number",
                details={"number": number},
            )
        return declaration

    def before(self, declaration: Declaration, until: datetime | None) -> Declaration:
        """Read state and milestone dates without a later release, amendment or void.

        The transition records the state just before a change. Row order breaks
        ties between actions by different processes within the same second.
        """
        if until is None or declaration.updated_at < until:
            return declaration
        stop = format_instant(until)
        row = self.session.query_one(
            "SELECT json_extract(payload,'$.from') AS state FROM audit_events "
            "WHERE entity='declaration' AND entity_id=? AND action='transition' "
            "AND at >= ? ORDER BY at, rowid LIMIT 1",
            (declaration.id, stop),
        )
        state = DeclarationState(row["state"]) if row and row["state"] else declaration.state
        lodged = declaration.lodged_at
        if lodged is not None and lodged >= until:
            previous = self.session.scalar(
                "SELECT MAX(created_at) FROM assessments WHERE declaration_id=? AND created_at < ?",
                (declaration.id, stop),
            )
            lodged = parse_instant(previous) if previous else None
        released = declaration.released_at
        return replace(
            declaration,
            state=state,
            lodged_at=lodged,
            released_at=released if released is not None and released < until else None,
            void_reason=declaration.void_reason if state is DeclarationState.VOID else None,
        )

    def lodged_in_window(
        self,
        *,
        start: datetime,
        end: datetime,
        trader_id: str | None = None,
    ) -> list[Declaration]:
        """Every declaration lodged between two instants, the day book's opening question."""
        require_window(start, end)
        sql = (
            f"SELECT {_DECLARATION_COLUMNS} FROM declarations "
            "WHERE lodged_at IS NOT NULL AND lodged_at >= ? AND lodged_at < ?"
        )
        params: list[object] = [format_instant(start), format_instant(end)]
        if trader_id is not None:
            sql += " AND trader_id = ?"
            params.append(trader_id)
        sql += " ORDER BY lodged_at ASC, id ASC"
        return [Declaration.from_row(row) for row in self.session.query(sql, tuple(params))]

    def all(self, spec: DeclarationFilter) -> list[Declaration]:
        clauses: list[str] = []
        params: list[object] = []
        if spec.trader_id:
            clauses.append("trader_id = ?")
            params.append(spec.trader_id)
        if spec.shipment_id:
            clauses.append("shipment_id = ?")
            params.append(spec.shipment_id)
        if spec.state is not None:
            clauses.append("state = ?")
            params.append(spec.state.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        tail, tail_params = limit_tail(spec.limit, spec.offset)
        rows = self.session.query(
            f"SELECT {_DECLARATION_COLUMNS} FROM declarations {where} ORDER BY created_at DESC {tail}",
            (*params, *tail_params),
        )
        return [Declaration.from_row(row) for row in rows]

    def search(self, text: str, *, limit: int | None = 50) -> list[dict[str, object]]:
        """Declarations whose number, notes, shipment, trader or lines mention the text.

        The desk searches by whatever is written on the paper in front of them - a number, a
        licence reference, a description off the invoice - and the answer has to say which
        part of the declaration matched, because "the laptops" is a line and "SHP-1" is the
        journey the goods came on. One query over the four places the text can live, so a
        reference is not missed because it was typed into a line rather than the header.
        """
        needle = like_pattern(text.strip())
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT d.id             AS id,
                   d.number         AS number,
                   d.state          AS state,
                   t.code           AS trader,
                   s.reference      AS shipment,
                   d.notes          AS notes,
                   (SELECT MIN(l.description) FROM declaration_lines l
                     WHERE l.declaration_id = d.id AND l.description LIKE ? ESCAPE '\\') AS matched_line,
                   (SELECT MIN(l.licence_ref) FROM declaration_lines l
                     WHERE l.declaration_id = d.id AND l.licence_ref LIKE ? ESCAPE '\\') AS matched_licence
              FROM declarations d
              JOIN traders t ON t.id = d.trader_id
              JOIN shipments s ON s.id = d.shipment_id
             WHERE d.number LIKE ? ESCAPE '\\'
                OR d.notes LIKE ? ESCAPE '\\'
                OR s.reference LIKE ? ESCAPE '\\'
                OR t.code LIKE ? ESCAPE '\\'
                OR EXISTS (SELECT 1 FROM declaration_lines l
                            WHERE l.declaration_id = d.id
                              AND (l.description LIKE ? ESCAPE '\\'
                                   OR l.licence_ref LIKE ? ESCAPE '\\'
                                   OR l.certificate_ref LIKE ? ESCAPE '\\'))
             ORDER BY d.created_at DESC, d.number ASC
             {tail}
            """,
            (needle, needle, needle, needle, needle, needle, needle, needle, needle, *tail_params),
        )
        return [dict(row) for row in rows]

    def duplicate_groups(self, *, limit: int | None = 50) -> list[dict[str, object]]:
        """Declarations that look like the same goods declared twice.

        Two live declarations on one shipment, for one trader, with the same assessed total is
        the shape of a double lodgement: the number typed twice, or a re-lodgement that opened a
        new declaration instead of amending the old one. The grouping is on the current
        assessment only, because a superseded version is history and voided declarations are
        excluded outright.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT d.shipment_id        AS shipment_id,
                   s.reference          AS shipment,
                   d.trader_id          AS trader_id,
                   t.code               AS trader,
                   a.total_cents        AS total_cents,
                   COUNT(*)             AS declarations,
                   GROUP_CONCAT(d.number) AS numbers
              FROM declarations d
              JOIN assessments a  ON a.declaration_id = d.id
              JOIN shipments s    ON s.id = d.shipment_id
              LEFT JOIN traders t ON t.id = d.trader_id
             WHERE a.state = 'final'
               AND a.superseded_by IS NULL
               AND d.state <> 'void'
             GROUP BY d.shipment_id, d.trader_id, a.total_cents
            HAVING COUNT(*) > 1
             ORDER BY COUNT(*) DESC, d.shipment_id
             {tail}
            """,
            tuple(tail_params),
        )
        return [dict(row) for row in rows]

    def update_state(
        self,
        declaration_id: str,
        state: DeclarationState,
        *,
        lodged_at: str | None = None,
        released_at: str | None = None,
        void_reason: str | None = None,
        payload: dict[str, object] | None = None,
    ) -> Declaration:
        current = self.get(declaration_id)
        self.session.execute(
            """
            UPDATE declarations
               SET state = ?, lodged_at = COALESCE(?, lodged_at),
                   released_at = COALESCE(?, released_at),
                   void_reason = COALESCE(?, void_reason),
                   updated_at = ?
             WHERE id = ?
            """,
            (
                state.value,
                lodged_at,
                released_at,
                void_reason,
                format_instant(self.session.clock.now()),
                declaration_id,
            ),
        )
        detail: dict[str, object] = {"from": current.state.value, "to": state.value}
        if payload:
            detail.update(payload)
        self.session.record("declaration", declaration_id, "transition", detail)
        return self.get(declaration_id)

    def set_hold(
        self,
        declaration_id: str,
        *,
        held_at: str | None,
        reason: str | None,
        resume_state: str | None,
    ) -> Declaration:
        """Record, or clear, the inspection hold on one declaration."""
        self.get(declaration_id)
        self.session.execute(
            """
            UPDATE declarations
               SET held_at = ?, hold_reason = ?, resume_state = ?, updated_at = ?
             WHERE id = ?
            """,
            (held_at, reason, resume_state, format_instant(self.session.clock.now()), declaration_id),
        )
        self.session.record(
            "declaration",
            declaration_id,
            "hold" if held_at else "hold_cleared",
            {"reason": reason or "", "resume_state": resume_state or ""},
        )
        return self.get(declaration_id)

    def has_manual_fx(self, declaration_id: str) -> bool:
        return bool(self.session.count("SELECT manual_fx FROM declarations WHERE id = ?", (declaration_id,)))

    def manual_fx_reason(self, declaration: Declaration) -> str | None:
        if self.has_manual_fx(declaration.id):
            rate = declaration.to_dict()["fx_rate"]
            return f"Manual FX override via set-costs for {declaration.currency} at {rate}"
        return None

    def clear_manual_fx(self, declaration_id: str) -> None:
        self.session.execute("UPDATE declarations SET manual_fx = 0 WHERE id = ?", (declaration_id,))

    def update_costs(
        self,
        declaration_id: str,
        *,
        freight_cents: int,
        insurance_cents: int,
        other_costs_cents: int,
        fx_rate_micro: int,
        manual_fx: bool = False,
    ) -> Declaration:
        self.get(declaration_id)
        self.session.execute(
            """
            UPDATE declarations
               SET freight_cents = ?, insurance_cents = ?, other_costs_cents = ?,
                   fx_rate_micro = ?, manual_fx = manual_fx OR ?, updated_at = ?
             WHERE id = ?
            """,
            (
                freight_cents,
                insurance_cents,
                other_costs_cents,
                fx_rate_micro,
                int(manual_fx),
                format_instant(self.session.clock.now()),
                declaration_id,
            ),
        )
        self.session.record(
            "declaration",
            declaration_id,
            "update",
            {
                "freight_cents": freight_cents,
                "insurance_cents": insurance_cents,
                "other_costs_cents": other_costs_cents,
                "fx_rate_micro": fx_rate_micro,
            },
        )
        return self.get(declaration_id)

    def last_release(self) -> dict[str, str]:
        """The latest release instant per shipment, for the dwell report."""
        rows = self.session.query(
            "SELECT shipment_id, MAX(released_at) AS last_release FROM declarations "
            "WHERE released_at IS NOT NULL GROUP BY shipment_id"
        )
        return {text_of(row, "shipment_id"): text_of(row, "last_release") for row in rows}

    def last_lodged(self) -> dict[str, str]:
        """The latest lodgement instant per trader, for the dormancy report.

        One query rather than a scan per trader: a desk with four hundred accounts would
        otherwise read the declaration table four hundred times to answer one question.
        """
        rows = self.session.query(
            "SELECT trader_id, MAX(lodged_at) AS last_lodged FROM declarations "
            "WHERE lodged_at IS NOT NULL GROUP BY trader_id"
        )
        return {text_of(row, "trader_id"): text_of(row, "last_lodged") for row in rows}
