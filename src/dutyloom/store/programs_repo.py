"""Persistence for preference programs."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.periods import DatePeriod
from dutyloom.spec.programs import PreferenceProgram, PreferenceProgramDraft
from dutyloom.store.db import Session

_COLUMNS = (
    "id, code, name, agreement, reduced_rate_bp, requires_certificate, origin_countries, "
    "valid_from, valid_to, active, created_at, updated_at"
)


@dataclass(frozen=True)
class ProgramFilter:
    """The filters a program listing accepts."""

    active_only: bool = True
    limit: int = 50
    offset: int = 0


class ProgramsRepo:
    """Reads and writes the ``preference_programs`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: PreferenceProgramDraft) -> PreferenceProgram:
        if not draft.origin_countries:
            raise DutyloomError(ErrorCode.INVALID_INPUT, "a program needs at least one eligible origin")
        program_id = self.session.ids.new(EntityPrefix.PROGRAM)
        now = format_instant(self.session.clock.now())
        try:
            self.session.execute(
                """
                INSERT INTO preference_programs (id, code, name, agreement, reduced_rate_bp,
                                                 requires_certificate, origin_countries,
                                                 valid_from, valid_to, active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    program_id,
                    draft.code,
                    draft.name,
                    draft.agreement,
                    draft.reduced_rate.basis_points,
                    1 if draft.requires_certificate else 0,
                    ",".join(country.strip().upper() for country in draft.origin_countries),
                    draft.valid_from.start.isoformat(),
                    draft.valid_from.end.isoformat(),
                    1 if draft.active else 0,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise DutyloomError(
                ErrorCode.DUPLICATE_CODE,
                "a program with that code already exists",
                details={"code": draft.code},
            ) from exc
        self.session.record("preference_program", program_id, "create", {"code": draft.code})
        return self.get(program_id)

    def get(self, program_id: str) -> PreferenceProgram:
        row = self.session.query_one(
            f"SELECT {_COLUMNS} FROM preference_programs WHERE id = ?", (program_id,)
        )
        if row is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND, "preference program not found", details={"id": program_id}
            )
        return PreferenceProgram.from_row(row)

    def find_by_code(self, code: str) -> PreferenceProgram | None:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM preference_programs WHERE code = ?", (code,))
        return PreferenceProgram.from_row(row) if row is not None else None

    def require_by_code(self, code: str) -> PreferenceProgram:
        """The program a caller named by code, or the refusal every door gives.

        Six callers - the quote, the line editor, the line command, two program commands and
        the CSV import - each wrote this lookup and its refusal out again. The refusal belongs
        beside the lookup.
        """
        program = self.find_by_code(code)
        if program is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no preference program with that code",
                details={"code": code},
            )
        return program

    def all(self, spec: ProgramFilter) -> list[PreferenceProgram]:
        where = "WHERE active = 1" if spec.active_only else ""
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM preference_programs {where} ORDER BY code LIMIT ? OFFSET ?",
            (spec.limit, spec.offset),
        )
        return [PreferenceProgram.from_row(row) for row in rows]

    def set_period(self, program_id: str, period: DatePeriod) -> PreferenceProgram:
        """Move a program's period, recording what it was."""
        current = self.get(program_id)
        self.session.execute(
            "UPDATE preference_programs SET valid_from = ?, valid_to = ?, updated_at = ? WHERE id = ?",
            (
                period.start.isoformat(),
                period.end.isoformat(),
                format_instant(self.session.clock.now()),
                program_id,
            ),
        )
        self.session.record(
            "preference_program",
            program_id,
            "extend",
            {"from": current.valid_from.end.isoformat(), "to": period.end.isoformat()},
        )
        return self.get(program_id)

    def set_active(self, program_id: str, active: bool) -> PreferenceProgram:
        self.get(program_id)
        self.session.execute(
            "UPDATE preference_programs SET active = ?, updated_at = ? WHERE id = ?",
            (1 if active else 0, format_instant(self.session.clock.now()), program_id),
        )
        self.session.record("preference_program", program_id, "update", {"active": active})
        return self.get(program_id)
