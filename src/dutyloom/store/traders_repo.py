"""Persistence for traders."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.spec.enums import TraderStatus
from dutyloom.spec.traders import Trader, TraderDraft
from dutyloom.store.db import Session
from dutyloom.store.sql import like_pattern, limit_tail, sort_clause

_COLUMNS = (
    "id, code, name, kind, status, tax_id, email, credit_terms_days, notes, created_at, "
    "updated_at, credit_limit_cents"
)


@dataclass(frozen=True)
class TraderFilter:
    """The filters a trader listing accepts."""

    status: TraderStatus | None = None
    text: str | None = None
    # None means every trader: a total read off a page is a smaller number than the debt.
    limit: int | None = 50
    offset: int = 0
    sort: str = "name"
    direction: str = "asc"


class TradersRepo:
    """Reads and writes the ``traders`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, draft: TraderDraft) -> Trader:
        trader_id = self.session.ids.new(EntityPrefix.TRADER)
        now = format_instant(self.session.clock.now())
        try:
            self.session.execute(
                """
                INSERT INTO traders (id, code, name, kind, status, tax_id, email,
                                     credit_terms_days, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trader_id,
                    draft.code,
                    draft.name,
                    draft.kind.value,
                    TraderStatus.ACTIVE.value,
                    draft.tax_id,
                    draft.email,
                    draft.credit_terms_days,
                    draft.notes,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise self._translate(exc, draft.code) from exc
        self.session.record(
            "trader",
            trader_id,
            "create",
            {"code": draft.code, "name": draft.name, "kind": draft.kind.value},
        )
        return self.get(trader_id)

    def get(self, trader_id: str) -> Trader:
        row = self.session.query_one(f"SELECT {_COLUMNS} FROM traders WHERE id = ?", (trader_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "trader not found", details={"id": trader_id})
        return Trader.from_row(row)

    def find_by_code(self, code: str) -> Trader | None:
        row = self.session.query_one(
            f"SELECT {_COLUMNS} FROM traders WHERE code = ? COLLATE NOCASE", (code.strip(),)
        )
        return Trader.from_row(row) if row is not None else None

    def find_by_name(self, name: str) -> list[Trader]:
        """Every trader whose name is exactly this, ignoring case."""
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM traders WHERE name = ? COLLATE NOCASE ORDER BY code",
            (name.strip(),),
        )
        return [Trader.from_row(row) for row in rows]

    def require_by_code(self, code: str) -> Trader:
        """The trader a caller named, by code or by name, or the refusal every door gives.

        The command helper, the reconciliation service, the trader comparison report and the
        payments import each wrote this lookup and its refusal out again - and one of them
        labelled the detail ``trader`` while the rest said ``code``.

        The desk types what is written on the paper in front of them, which is as often the
        account's name as its code, and never in a fixed case: "acme" and "Acme Imports Ltd" are
        the same account as "ACME". A name shared by two accounts is refused as ambiguous rather
        than answered with whichever came first.
        """
        trader = self.find_by_code(code)
        if trader is not None:
            return trader
        named = self.find_by_name(code)
        if len(named) == 1:
            return named[0]
        if len(named) > 1:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "more than one trader has that name; name the one you mean by its code",
                details={"name": code, "codes": [row.code for row in named]},
            )
        raise DutyloomError(
            ErrorCode.NOT_FOUND,
            "no trader with that code or name",
            details={"code": code},
        )

    def every(self) -> list[Trader]:
        """Every trader on the book, by code.

        A fold over a day has to visit accounts that did nothing as well: the question is which of
        them to chase, and a trader who lodged nothing but still owes money is the answer to it.
        """
        rows = self.session.query(f"SELECT {_COLUMNS} FROM traders ORDER BY code")
        return [Trader.from_row(row) for row in rows]

    def all(self, spec: TraderFilter) -> list[Trader]:
        clauses: list[str] = []
        params: list[object] = []
        if spec.status is not None:
            clauses.append("status = ?")
            params.append(spec.status.value)
        if spec.text:
            clauses.append("(name LIKE ? ESCAPE '\\' OR code LIKE ? ESCAPE '\\')")
            pattern = like_pattern(spec.text)
            params.extend([pattern, pattern])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = sort_clause(spec.sort, spec.direction)
        tail, tail_params = limit_tail(spec.limit, spec.offset)
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM traders {where} ORDER BY {order} {tail}",
            (*params, *tail_params),
        )
        return [Trader.from_row(row) for row in rows]

    def search(self, text: str, *, limit: int | None = 50) -> list[dict[str, object]]:
        """Traders whose code, name, tax id, email or notes mention the text.

        The phone rings with a name, not a code, and the desk has to find the account before it
        can answer anything about it. One query over the five places a trader's identity is
        written, with the status and the credit ceiling beside it, so the answer is who they are
        and whether they can declare today.
        """
        needle = like_pattern(text.strip())
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT t.id           AS id,
                   t.code         AS code,
                   t.name         AS name,
                   t.status       AS status,
                   t.tax_id       AS tax_id,
                   t.email        AS email,
                   t.notes        AS notes,
                   t.credit_limit_cents AS credit_limit_cents
              FROM traders t
             WHERE t.code LIKE ? ESCAPE '\\'
                OR t.name LIKE ? ESCAPE '\\'
                OR t.tax_id LIKE ? ESCAPE '\\'
                OR t.email LIKE ? ESCAPE '\\'
                OR t.notes LIKE ? ESCAPE '\\'
             ORDER BY t.code ASC
             {tail}
            """,
            (needle, needle, needle, needle, needle, *tail_params),
        )
        return [dict(row) for row in rows]

    def count(self, spec: TraderFilter) -> int:
        clauses: list[str] = []
        params: list[object] = []
        if spec.status is not None:
            clauses.append("status = ?")
            params.append(spec.status.value)
        if spec.text:
            clauses.append("(name LIKE ? ESCAPE '\\' OR code LIKE ? ESCAPE '\\')")
            pattern = like_pattern(spec.text)
            params.extend([pattern, pattern])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.session.count(f"SELECT COUNT(*) FROM traders {where}", tuple(params))

    def set_status(self, trader_id: str, status: TraderStatus) -> Trader:
        current = self.get(trader_id)
        if current.status is status:
            return current
        self.session.execute(
            "UPDATE traders SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, format_instant(self.session.clock.now()), trader_id),
        )
        self.session.record(
            "trader",
            trader_id,
            "transition",
            {"from": current.status.value, "to": status.value},
        )
        return self.get(trader_id)

    def set_credit_limit(self, trader_id: str, limit: Money | None) -> Trader:
        """Set or clear the ceiling on the duty this trader may owe at once."""
        self.session.execute(
            "UPDATE traders SET credit_limit_cents = ?, updated_at = ? WHERE id = ?",
            (
                None if limit is None else limit.cents,
                format_instant(self.session.clock.now()),
                trader_id,
            ),
        )
        return self.get(trader_id)

    def update_contact(
        self,
        trader_id: str,
        *,
        name: str | None = None,
        email: str | None = None,
        tax_id: str | None = None,
        credit_terms_days: int | None = None,
        notes: str | None = None,
    ) -> Trader:
        current = self.get(trader_id)
        updated = Trader(
            id=current.id,
            code=current.code,
            name=name if name is not None else current.name,
            kind=current.kind,
            status=current.status,
            tax_id=tax_id if tax_id is not None else current.tax_id,
            email=email if email is not None else current.email,
            credit_terms_days=(
                credit_terms_days if credit_terms_days is not None else current.credit_terms_days
            ),
            notes=notes if notes is not None else current.notes,
            created_at=current.created_at,
            updated_at=self.session.clock.now(),
        )
        self.session.execute(
            """
            UPDATE traders
               SET name = ?, email = ?, tax_id = ?, credit_terms_days = ?, notes = ?, updated_at = ?
             WHERE id = ?
            """,
            (
                updated.name,
                updated.email,
                updated.tax_id,
                updated.credit_terms_days,
                updated.notes,
                format_instant(updated.updated_at),
                trader_id,
            ),
        )
        self.session.record(
            "trader",
            trader_id,
            "update",
            {
                "name": updated.name,
                "email": updated.email,
                "credit_terms_days": updated.credit_terms_days,
            },
        )
        return self.get(trader_id)

    def _translate(self, error: sqlite3.IntegrityError, code: str) -> DutyloomError:
        message = str(error)
        if "traders.code" in message:
            return DutyloomError(
                ErrorCode.DUPLICATE_CODE,
                "a trader with that code already exists",
                details={"code": code},
            )
        return DutyloomError(
            ErrorCode.DATABASE_CORRUPT,
            "trader write rejected by the database",
            details={"error": message},
        )
