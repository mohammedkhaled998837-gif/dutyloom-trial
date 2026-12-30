"""Persistence for the tariff schedule."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.enums import DutyBasis
from dutyloom.spec.tariff import Heading, HeadingDraft
from dutyloom.store.db import Session
from dutyloom.store.sql import like_pattern, limit_tail, sort_clause

_COLUMNS = (
    "id, code, description, unit, basis, ad_valorem_bp, specific_rate_cents, min_duty_cents, "
    "max_duty_cents, restricted, licence_authority, de_minimis_cents, created_at, updated_at"
)


@dataclass(frozen=True)
class HeadingFilter:
    """The filters a schedule listing accepts."""

    basis: DutyBasis | None = None
    restricted: bool | None = None
    text: str | None = None
    # None means the whole schedule: a licence-gap report crossed with a page of headings
    # would leave headings unlisted, not uncovered.
    limit: int | None = 50
    offset: int = 0
    sort: str = "code"
    direction: str = "asc"


class TariffRepo:
    """Reads and writes the ``headings`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: HeadingDraft) -> Heading:
        """Add one heading, refusing a restricted heading with no authority to name.

        The rule lives at the writer rather than at a command, because a heading arrives through
        more than one door - the command, a schedule downloaded from an authority, a fixture - and
        a restricted heading with no authority leaves the trader told to get a licence from
        nobody. Every door gets the same answer because there is one answer to give.
        """
        if draft.restricted and not (draft.licence_authority or "").strip():
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a restricted heading needs the authority that issues its licence",
                details={"code": draft.code},
            )
        heading_id = self.session.ids.new(EntityPrefix.HEADING)
        now = format_instant(self.session.clock.now())
        try:
            self.session.execute(
                """
                INSERT INTO headings (id, code, description, unit, basis, ad_valorem_bp,
                                      specific_rate_cents, min_duty_cents, max_duty_cents,
                                      restricted, licence_authority, de_minimis_cents,
                                      created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    heading_id,
                    draft.code,
                    draft.description,
                    draft.unit,
                    draft.basis.value,
                    draft.ad_valorem_rate.basis_points if draft.ad_valorem_rate else 0,
                    draft.specific_rate.cents if draft.specific_rate else 0,
                    draft.min_duty.cents if draft.min_duty else None,
                    draft.max_duty.cents if draft.max_duty else None,
                    1 if draft.restricted else 0,
                    draft.licence_authority,
                    draft.de_minimis.cents if draft.de_minimis else None,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            if "headings.code" in str(exc):
                raise DutyloomError(
                    ErrorCode.DUPLICATE_CODE,
                    "a heading with that code already exists",
                    details={"code": draft.code},
                ) from exc
            raise DutyloomError(ErrorCode.DATABASE_CORRUPT, "heading write rejected by the database") from exc
        self.session.record(
            "heading",
            heading_id,
            "create",
            {"code": draft.code, "basis": draft.basis.value},
        )
        return self.get(heading_id)

    def get(self, heading_id: str) -> Heading:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM headings WHERE id = ?", (heading_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "heading not found", details={"id": heading_id})
        return Heading.from_row(row)

    def find_by_code(self, code: str) -> Heading | None:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM headings WHERE code = ?", (code,))
        return Heading.from_row(row) if row is not None else None

    def require_by_code(self, code: str) -> Heading:
        """The heading a caller named by code, or the refusal every door gives.

        Nine callers - the quote, five commands, two reports and the line import - each wrote this
        lookup and its refusal out again. The refusal belongs beside the lookup.
        """
        heading = self.find_by_code(code.strip())
        if heading is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no heading with that code",
                details={"code": code},
            )
        return heading

    def require_many(self, heading_ids: list[str]) -> dict[str, Heading]:
        """Load many headings in one query, keyed by id; missing ids are reported."""
        if not heading_ids:
            return {}
        payload = json.dumps(sorted(set(heading_ids)))
        rows = self.session.query(
            f"""
            SELECT {_COLUMNS}
              FROM headings
             WHERE id IN (SELECT value FROM json_each(?))
            """,
            (payload,),
        )
        found = {row["id"]: Heading.from_row(row) for row in rows}
        missing = [heading_id for heading_id in heading_ids if heading_id not in found]
        if missing:
            raise DutyloomError(
                ErrorCode.NOT_FOUND, "some headings do not exist", details={"missing": missing}
            )
        return found

    def all(self, spec: HeadingFilter) -> list[Heading]:
        clauses: list[str] = []
        params: list[object] = []
        if spec.basis is not None:
            clauses.append("basis = ?")
            params.append(spec.basis.value)
        if spec.restricted is not None:
            clauses.append("restricted = ?")
            params.append(1 if spec.restricted else 0)
        if spec.text:
            clauses.append("(code LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')")
            pattern = like_pattern(spec.text)
            params.extend([pattern, pattern])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = sort_clause(spec.sort, spec.direction, allowed=("code", "description", "created_at"))
        tail, tail_params = limit_tail(spec.limit, spec.offset)
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM headings {where} ORDER BY {order} {tail}",
            (*params, *tail_params),
        )
        return [Heading.from_row(row) for row in rows]

    def update_duty(
        self,
        heading_id: str,
        *,
        ad_valorem_rate_bp: int | None = None,
        specific_rate_cents: int | None = None,
        restricted: bool | None = None,
        basis: DutyBasis | None = None,
        min_duty_cents: int | None = None,
        max_duty_cents: int | None = None,
        de_minimis_cents: int | None = None,
    ) -> Heading:
        current = self.get(heading_id)
        new_bp = current.ad_valorem_rate.basis_points if ad_valorem_rate_bp is None else ad_valorem_rate_bp
        new_specific = current.specific_rate.cents if specific_rate_cents is None else specific_rate_cents
        new_restricted = current.restricted if restricted is None else restricted
        floor = current.min_duty.cents if current.min_duty is not None else None
        ceiling = current.max_duty.cents if current.max_duty is not None else None
        floor = floor if min_duty_cents is None else min_duty_cents
        ceiling = ceiling if max_duty_cents is None else max_duty_cents
        if floor is not None and ceiling is not None and floor > ceiling:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "minimum duty exceeds maximum duty")
        self.session.execute(
            """
            UPDATE headings
               SET ad_valorem_bp = ?, specific_rate_cents = ?, restricted = ?, updated_at = ?,
                   basis = ?, min_duty_cents = ?, max_duty_cents = ?,
                   de_minimis_cents = COALESCE(?, de_minimis_cents)
             WHERE id = ?
            """,
            (
                new_bp,
                new_specific,
                1 if new_restricted else 0,
                format_instant(self.session.clock.now()),
                (basis or current.basis).value,
                floor,
                ceiling,
                de_minimis_cents,
                heading_id,
            ),
        )
        self.session.record(
            "heading",
            heading_id,
            "update",
            {"ad_valorem_bp": new_bp, "specific_rate_cents": new_specific},
        )
        return self.get(heading_id)
