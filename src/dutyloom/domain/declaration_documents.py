"""Filing the documents a declaration is lodged with.

Customs does not take a declaration on its own, and the desk checks the papers by the
reference on their face. A document therefore belongs to a declaration and is filed while the
declaration is still being put together: once it is lodged, the papers are what the
declaration was lodged with, and changing the file afterwards would rewrite the record of
what was presented.
"""

from __future__ import annotations

from datetime import date

from dutyloom.domain.context import Repos
from dutyloom.domain.declaration_guards import DeclarationGuards
from dutyloom.domain.validation import require_code, require_day, require_notes, require_reference
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.spec.documents import DeclarationDocument

__all__ = ["DeclarationDocumentService"]


class DeclarationDocumentService(DeclarationGuards):
    """Files, lists and removes the documents attached to a declaration."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def attach(
        self,
        declaration_id: str,
        *,
        kind: str,
        reference: str,
        issued_on: str | None = None,
        notes: str | None = None,
    ) -> DeclarationDocument:
        """File a document against a draft declaration, refusing a duplicate reference.

        The same invoice filed twice would make the desk read one paper as two, so a document
        of the same kind with the same reference on the same declaration is refused rather
        than stacked.
        """
        declaration = self.require_editable(declaration_id)
        code = require_code(kind, field="document kind")
        face = require_reference(reference)
        if self.repos.documents.find(declaration.id, kind=code, reference=face) is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "that document is already filed on this declaration",
                details={"declaration": declaration.number, "kind": code, "reference": face},
            )
        return self.repos.documents.attach(
            declaration.id,
            kind=code,
            reference=face,
            issued_on=_day_or_none(issued_on),
            notes=require_notes(notes),
        )

    def copy_from(self, declaration_id: str, source_declaration_id: str) -> dict[str, object]:
        """File the same papers on this declaration as another one on the same shipment.

        One bill of lading often covers several declarations, and the same invoice can be split
        across two of them: the paper is the same, but each declaration is lodged with its own
        copy of the reference. Retyping the references is where a character goes missing, so
        they are copied - only between declarations of the same shipment and trader, because a
        paper that covers one journey does not cover another.

        A reference already filed on the target is skipped rather than refused: copying a set
        twice should leave the same file, not fail the second time.
        """
        target = self.require_editable(declaration_id)
        source = self.repos.declarations.get(source_declaration_id)
        if source.id == target.id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a declaration cannot copy its own documents",
                details={"declaration": target.number},
            )
        if source.shipment_id != target.shipment_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "documents only copy between declarations on the same shipment",
                details={"from": source.number, "to": target.number},
            )
        if source.trader_id != target.trader_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "documents only copy between declarations of the same trader",
                details={"from": source.number, "to": target.number},
            )
        filed = {document.kind for document in self.repos.documents.for_declaration(target.id)}
        copied: list[DeclarationDocument] = []
        skipped: list[str] = []
        for document in self.repos.documents.for_declaration(source.id):
            if document.kind in filed:
                skipped.append(f"{document.kind}:{document.reference}")
                continue
            copied.append(
                self.repos.documents.attach(
                    target.id,
                    kind=document.kind,
                    reference=document.reference,
                    issued_on=document.issued_on,
                    notes=document.notes,
                )
            )
        return {
            "declaration": target.number,
            "from": source.number,
            "copied": len(copied),
            "skipped": skipped,
            "rows": [document.to_dict() for document in copied],
        }

    def documents(self, declaration_id: str) -> dict[str, object]:
        """Every document on a declaration, with what the lodgement desk will ask for."""
        declaration = self.repos.declarations.get(declaration_id)
        documents = self.repos.documents.for_declaration(declaration.id)
        kinds = sorted({document.kind for document in documents})
        return {
            "declaration": declaration.number,
            "state": declaration.state.value,
            "documents": len(documents),
            "kinds": kinds,
            "rows": [document.to_dict() for document in documents],
        }

    def detach(self, declaration_id: str, document_id: str) -> DeclarationDocument:
        """Take a document off a draft declaration, returning what was removed."""
        declaration = self.require_editable(declaration_id)
        document = self.repos.documents.get(document_id)
        if document.declaration_id != declaration.id:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "that document is not filed on this declaration",
                details={"document": document_id, "declaration": declaration.number},
            )
        self.repos.documents.detach(document.id)
        return document


def _day_or_none(text: str | None) -> date | None:
    if text is None:
        return None
    return require_day(text, field="issued date")
