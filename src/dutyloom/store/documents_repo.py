"""The documents filed against declarations.

Its own repository because a document is its own record: it is written once, read with the
declaration it belongs to, and taken off only while the declaration is still a draft. Nothing
about a document is money, so nothing here touches the ledger.
"""

from __future__ import annotations

from datetime import date

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.spec.documents import DeclarationDocument
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail

_DOCUMENT_COLUMNS = "id, declaration_id, kind, reference, issued_on, notes, created_at"


class DocumentsRepo:
    """Reads and writes the document references filed against a declaration."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def attach(
        self,
        declaration_id: str,
        *,
        kind: str,
        reference: str,
        issued_on: date | None = None,
        notes: str | None = None,
    ) -> DeclarationDocument:
        """File one document against a declaration."""
        document_id = self.session.ids.new(EntityPrefix.DOCUMENT)
        now = format_instant(self.session.clock.now())
        self.session.execute(
            """
            INSERT INTO declaration_documents (id, declaration_id, kind, reference, issued_on,
                                               notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document_id,
                declaration_id,
                kind,
                reference,
                issued_on.isoformat() if issued_on else None,
                notes,
                now,
            ),
        )
        self.session.record(
            "declaration_document",
            document_id,
            "attach",
            {"declaration_id": declaration_id, "kind": kind, "reference": reference},
        )
        return self.get(document_id)

    def get(self, document_id: str) -> DeclarationDocument:
        rows = self.session.query(
            f"SELECT {_DOCUMENT_COLUMNS} FROM declaration_documents WHERE id = ?",
            (document_id,),
        )
        if not rows:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "no document with that id",
                details={"id": document_id},
            )
        return DeclarationDocument.from_row(rows[0])

    def for_declaration(self, declaration_id: str) -> list[DeclarationDocument]:
        """Every document on a declaration, in the order it was filed."""
        rows = self.session.query(
            f"SELECT {_DOCUMENT_COLUMNS} FROM declaration_documents "
            "WHERE declaration_id = ? ORDER BY created_at ASC, id ASC",
            (declaration_id,),
        )
        return [DeclarationDocument.from_row(row) for row in rows]

    def find(self, declaration_id: str, *, kind: str, reference: str) -> DeclarationDocument | None:
        """The document with that kind and reference on that declaration, if it is there."""
        rows = self.session.query(
            f"SELECT {_DOCUMENT_COLUMNS} FROM declaration_documents "
            "WHERE declaration_id = ? AND kind = ? AND reference = ?",
            (declaration_id, kind, reference),
        )
        return DeclarationDocument.from_row(rows[0]) if rows else None

    def in_window(self, *, start: str, end: str, limit: int | None = None) -> list[dict[str, object]]:
        """Every document filed between two instants, with the declaration and trader it belongs to.

        Read as one join rather than a document at a time: the register a broker audits is a
        period of filings, and a report that walked each declaration would read the whole book.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT doc.id             AS id,
                   doc.kind           AS kind,
                   doc.reference      AS reference,
                   doc.issued_on      AS issued_on,
                   doc.created_at     AS created_at,
                   d.number           AS declaration,
                   t.code             AS trader
              FROM declaration_documents doc
              JOIN declarations d ON d.id = doc.declaration_id
              JOIN traders t ON t.id = d.trader_id
             WHERE doc.created_at >= ? AND doc.created_at <= ?
             ORDER BY doc.created_at ASC, doc.id ASC
             {tail}
            """,
            (start, end, *tail_params),
        )
        return [dict(row) for row in rows]

    def timing_for_lodged(self, *, limit: int | None = None) -> list[dict[str, object]]:
        """How the papers on each lodged declaration sit against the day it was lodged.

        A paper filed before the declaration went in is the file being built; one filed after
        is a paper the desk did not have when it made the entry, which is the finding an audit
        asks about. Declarations with no papers at all come back with a zero count so they can
        be seen rather than silently absent.
        """
        tail, tail_params = limit_tail(limit)
        rows = self.session.query(
            f"""
            SELECT d.number            AS declaration,
                   t.code              AS trader,
                   d.state             AS state,
                   d.lodged_at         AS lodged_at,
                   COUNT(doc.id)       AS documents,
                   MIN(doc.created_at) AS first_filed_at,
                   MAX(doc.created_at) AS last_filed_at,
                   SUM(CASE WHEN doc.created_at > d.lodged_at THEN 1 ELSE 0 END) AS filed_late
              FROM declarations d
              JOIN traders t ON t.id = d.trader_id
              LEFT JOIN declaration_documents doc ON doc.declaration_id = d.id
             WHERE d.lodged_at IS NOT NULL
             GROUP BY d.id, d.number, t.code, d.state, d.lodged_at
             ORDER BY d.lodged_at ASC, d.number ASC
             {tail}
            """,
            tuple(tail_params),
        )
        return [dict(row) for row in rows]

    def detach(self, document_id: str) -> None:
        self.session.execute("DELETE FROM declaration_documents WHERE id = ?", (document_id,))
        self.session.record("declaration_document", document_id, "detach", {})
