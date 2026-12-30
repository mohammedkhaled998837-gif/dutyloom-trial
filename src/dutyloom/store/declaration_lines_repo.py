"""The line side of the declarations repository.

Split out of :mod:`dutyloom.store.declarations_repo` when that module passed the size a
reviewer can hold. A declaration is the paper; its lines are the goods, and the two are
written by different commands on different days. The methods are mixed into
:class:`dutyloom.store.declarations_repo.DeclarationsRepo`, so callers still reach them as
``repos.declarations``.
"""

from __future__ import annotations

import sqlite3

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.declarations import DeclarationLine, DeclarationLineDraft
from dutyloom.store.db import Session

_LINE_COLUMNS = (
    "id, declaration_id, line_no, heading_id, description, quantity_milli, unit_price_cents, "
    "origin_country, preference_program_id, certificate_ref, licence_ref, created_at, updated_at"
)


class DeclarationLinesBook:
    """The line half of the declarations repository."""

    session: Session

    def add_line(self, declaration_id: str, draft: DeclarationLineDraft) -> DeclarationLine:
        next_no = self.session.count(
            "SELECT COALESCE(MAX(line_no), 0) + 1 FROM declaration_lines WHERE declaration_id = ?",
            (declaration_id,),
        )
        line_id = self.session.ids.new(EntityPrefix.DECLARATION_LINE)
        now = format_instant(self.session.clock.now())
        try:
            self.session.execute(
                """
                INSERT INTO declaration_lines (id, declaration_id, line_no, heading_id, description,
                                               quantity_milli, unit_price_cents, origin_country,
                                               preference_program_id, certificate_ref, licence_ref,
                                               created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    line_id,
                    declaration_id,
                    next_no,
                    draft.heading_id,
                    draft.description,
                    draft.quantity.milli,
                    draft.unit_price.cents,
                    draft.origin_country.strip().upper(),
                    draft.preference_program_id,
                    draft.certificate_ref,
                    draft.licence_ref,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "a heading or program referenced by this line does not exist",
                details={"error": str(exc)},
            ) from exc
        self.session.record(
            "declaration_line",
            line_id,
            "create",
            {"declaration_id": declaration_id, "line_no": next_no, "heading_id": draft.heading_id},
        )
        return self.get_line(line_id)

    def get_line(self, line_id: str) -> DeclarationLine:
        row = self.session.query_one(
            f"SELECT {_LINE_COLUMNS} FROM declaration_lines WHERE id = ?", (line_id,)
        )
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "declaration line not found", details={"id": line_id})
        return DeclarationLine.from_row(row)

    def lines(self, declaration_id: str) -> list[DeclarationLine]:
        rows = self.session.query(
            f"SELECT {_LINE_COLUMNS} FROM declaration_lines WHERE declaration_id = ? ORDER BY line_no",
            (declaration_id,),
        )
        return [DeclarationLine.from_row(row) for row in rows]

    def line_count(self, declaration_id: str) -> int:
        return self.session.count(
            "SELECT COUNT(*) FROM declaration_lines WHERE declaration_id = ?", (declaration_id,)
        )

    def reorder_line(self, declaration_id: str, line_id: str, position: int) -> list[DeclarationLine]:
        """Put a line at a position in the declaration's list, keeping the others in order.

        ``line_no`` is unique within a declaration, so the whole list is first moved out of
        the way and then written back in its new order; a straight swap would collide with
        the row it is swapping with.
        """
        lines = self.lines(declaration_id)
        ordered = [line.id for line in lines]
        if line_id not in ordered:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "that line is not on this declaration",
                details={"line_id": line_id, "declaration_id": declaration_id},
            )
        ordered.remove(line_id)
        ordered.insert(max(0, min(position, len(ordered))), line_id)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            "UPDATE declaration_lines SET line_no = line_no + 10000 WHERE declaration_id = ?",
            (declaration_id,),
        )
        for index, ident in enumerate(ordered, start=1):
            self.session.execute(
                "UPDATE declaration_lines SET line_no = ?, updated_at = ? WHERE id = ?",
                (index, now, ident),
            )
        self.session.record("declaration_line", line_id, "reorder", {"position": position})
        return self.lines(declaration_id)

    def move_line(self, line_id: str, target_declaration_id: str) -> DeclarationLine:
        """Move a line onto another declaration, renumbering it at the end of that one.

        The line keeps its heading, quantity, price, origin and references; only the
        declaration it belongs to and its position change. A split consignment is two
        declarations about the same goods, not a copy of them.
        """
        line = self.get_line(line_id)
        next_no = self.session.count(
            "SELECT COALESCE(MAX(line_no), 0) + 1 FROM declaration_lines WHERE declaration_id = ?",
            (target_declaration_id,),
        )
        self.session.execute(
            "UPDATE declaration_lines SET declaration_id = ?, line_no = ?, updated_at = ? WHERE id = ?",
            (target_declaration_id, next_no, format_instant(self.session.clock.now()), line_id),
        )
        self.session.record(
            "declaration_line",
            line_id,
            "move",
            {"from": line.declaration_id, "to": target_declaration_id, "line_no": next_no},
        )
        return self.get_line(line_id)

    def delete(self, declaration_id: str) -> None:
        """Remove a draft and its lines; the caller has checked nothing depends on it."""
        self.session.execute("DELETE FROM declaration_lines WHERE declaration_id = ?", (declaration_id,))
        self.session.execute("DELETE FROM declarations WHERE id = ?", (declaration_id,))
        self.session.record("declaration", declaration_id, "discard", {})

    def delete_line(self, line_id: str) -> None:
        line = self.get_line(line_id)
        self.session.execute("DELETE FROM declaration_lines WHERE id = ?", (line_id,))
        self.session.record(
            "declaration_line",
            line_id,
            "delete",
            {"declaration_id": line.declaration_id, "line_no": line.line_no},
        )

    def set_line_preference(
        self,
        line_id: str,
        *,
        preference_program_id: str | None,
        certificate_ref: str | None,
    ) -> DeclarationLine:
        self.get_line(line_id)
        self.session.execute(
            """
            UPDATE declaration_lines
               SET preference_program_id = ?, certificate_ref = ?, updated_at = ?
             WHERE id = ?
            """,
            (
                preference_program_id,
                certificate_ref,
                format_instant(self.session.clock.now()),
                line_id,
            ),
        )
        self.session.record(
            "declaration_line",
            line_id,
            "update",
            {"preference_program_id": preference_program_id, "certificate_ref": certificate_ref},
        )
        return self.get_line(line_id)

    def update_line(
        self,
        line_id: str,
        *,
        description: str | None = None,
        heading_id: str | None = None,
        quantity: Quantity | None = None,
        unit_price: Money | None = None,
        origin_country: str | None = None,
    ) -> DeclarationLine:
        """Change the facts of a line; the caller has checked the declaration is a draft."""
        current = self.get_line(line_id)
        self.session.execute(
            """
            UPDATE declaration_lines
               SET heading_id = ?, description = ?, quantity_milli = ?, unit_price_cents = ?,
                   origin_country = ?, updated_at = ?
             WHERE id = ?
            """,
            (
                heading_id or current.heading_id,
                current.description if description is None else description,
                current.quantity.milli if quantity is None else quantity.milli,
                current.unit_price.cents if unit_price is None else unit_price.cents,
                current.origin_country if origin_country is None else origin_country,
                format_instant(self.session.clock.now()),
                line_id,
            ),
        )
        self.session.record(
            "declaration_line",
            line_id,
            "update",
            {
                "heading_id": heading_id or current.heading_id,
                "quantity_milli": (current.quantity if quantity is None else quantity).milli,
                "unit_price_cents": (current.unit_price if unit_price is None else unit_price).cents,
            },
        )
        return self.get_line(line_id)

    def set_line_licence(self, line_id: str, licence_ref: str | None) -> DeclarationLine:
        self.get_line(line_id)
        self.session.execute(
            "UPDATE declaration_lines SET licence_ref = ?, updated_at = ? WHERE id = ?",
            (licence_ref, format_instant(self.session.clock.now()), line_id),
        )
        self.session.record("declaration_line", line_id, "update", {"licence_ref": licence_ref})
        return self.get_line(line_id)
