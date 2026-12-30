"""Filing a batch of document references from a spreadsheet.

The desk keeps the papers as a list - one row per declaration per paper - and typing them one
command at a time is how the ninth reference loses a character. The file names the declaration,
the kind, the reference and, optionally, the issue day and a note.

Every row is checked before any of them is filed, so a bad row leaves the file exactly as it
was: an unknown declaration, a declaration that is no longer a draft, a duplicate reference, or
an issue day that is not a day all stop the batch at the row that carries them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from dutyloom.domain.context import Repos
from dutyloom.domain.declaration_documents import DeclarationDocumentService
from dutyloom.domain.validation import require_day, require_reference
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.csv_io import CsvRow, read_rows
from dutyloom.spec.documents import DeclarationDocument

REQUIRED_COLUMNS = ("declaration", "kind", "reference")
OPTIONAL_COLUMNS = ("issued", "notes")


@dataclass(frozen=True)
class PlannedDocument:
    """One row of the file, read and checked, before anything is filed."""

    declaration: str
    declaration_id: str
    kind: str
    reference: str
    issued_on: str | None
    notes: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "declaration": self.declaration,
            "kind": self.kind,
            "reference": self.reference,
            "issued_on": self.issued_on,
        }


@dataclass
class DocumentsImport:
    """What a batch import filed, or would file on a dry run."""

    dry_run: bool
    planned: list[PlannedDocument] = field(default_factory=list)
    filed: list[DeclarationDocument] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        if self.dry_run:
            return {
                "dry_run": True,
                "would_file": len(self.filed),
                "rows": [document.to_dict() for document in self.filed],
            }
        return {
            "dry_run": False,
            "filed": len(self.filed),
            "rows": [document.to_dict() for document in self.filed],
        }


def _row(repos: Repos, row: CsvRow) -> PlannedDocument:
    number = require_reference(row.require("declaration"), field="declaration number")
    try:
        declaration = repos.declarations.require_by_number(number)
    except DutyloomError as exc:
        raise DutyloomError(
            exc.code, f"row {row.number}: {exc.message}", details={"row": row.number, **exc.details}
        ) from exc
    issued = row.optional("issued")
    return PlannedDocument(
        declaration=declaration.number,
        declaration_id=declaration.id,
        kind=row.require("kind").strip().lower(),
        reference=require_reference(row.require("reference")),
        issued_on=require_day(issued, field="issued date").isoformat() if issued else None,
        notes=row.optional("notes"),
    )


def read_batch(repos: Repos, path: Path) -> list[PlannedDocument]:
    """Read and check every row of the file without filing anything."""
    rows = read_rows(
        path,
        required=REQUIRED_COLUMNS,
        optional=(*OPTIONAL_COLUMNS, "trader_code", "filed_at"),
        aliases={"issued_on": "issued"},
    )
    planned: list[PlannedDocument] = []
    seen: set[tuple[str, str, str]] = set()
    for row in rows:
        entry = _row(repos, row)
        key = (entry.declaration, entry.kind, entry.reference)
        if key in seen:
            raise DutyloomError(
                ErrorCode.IMPORT_ROW_INVALID,
                f"row {row.number}: that document appears twice in this file",
                details={"row": row.number, "reference": entry.reference},
            )
        seen.add(key)
        planned.append(entry)
    return planned


def import_documents(repos: Repos, path: Path, *, dry_run: bool = False) -> DocumentsImport:
    """File one document per row, or say what the batch would file.

    The dry run files the papers for real and then undoes it, rather than reading the file a second
    way: a plan that skipped the filing would not know that a reference is already on the
    declaration, and would promise a batch the real run then refuses.
    """
    planned = read_batch(repos, path)
    if dry_run:
        with repos.session.savepoint():
            filed = _file(repos, planned)
        return DocumentsImport(dry_run=True, planned=planned, filed=filed)
    filed = _file(repos, planned)
    repos.session.record(
        "declaration_document",
        "import",
        "import",
        {"file": path.name, "documents": len(filed)},
    )
    return DocumentsImport(dry_run=False, planned=planned, filed=filed)


def _file(repos: Repos, planned: list[PlannedDocument]) -> list[DeclarationDocument]:
    """File every planned paper, refusing the first one the file cannot take."""
    service = DeclarationDocumentService(repos)
    return [
        service.attach(
            entry.declaration_id,
            kind=entry.kind,
            reference=entry.reference,
            issued_on=entry.issued_on,
            notes=entry.notes,
        )
        for entry in planned
    ]
