"""Which headings ask for a paper of their own, and where that paper is still missing.

A heading's documents are a rule of the authority and live in the settings, which is the right
place for them and the wrong place to read from: nobody auditing the book reads a settings
table. This report is that mapping read as a list, with the open declarations that are waiting
on each paper, so the two questions a desk actually asks - what does this heading need, and who
is short of it - are answered from the same rows the lodgement check reads.

A heading with a mapping and nothing missing still appears: it is the row that says the rule is
being kept.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.spec.declarations import EDITABLE_STATES
from dutyloom.store.declarations_repo import DeclarationFilter

OPEN_STATES = EDITABLE_STATES


@dataclass(frozen=True)
class HeadingDocumentRow:
    """One heading, the papers it asks for, and the open declarations short of them."""

    heading: str
    description: str
    kinds: tuple[str, ...]
    open_declarations: int
    missing_declarations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading,
            "description": self.description,
            "kinds": list(self.kinds),
            "open_declarations": self.open_declarations,
            "missing_declarations": list(self.missing_declarations),
        }


@dataclass(frozen=True)
class HeadingDocumentsReport:
    """Every heading with a document rule, the ones short of a paper first."""

    rows: tuple[HeadingDocumentRow, ...]

    @property
    def headings(self) -> int:
        return len(self.rows)

    @property
    def missing(self) -> int:
        return sum(len(row.missing_declarations) for row in self.rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "headings": self.headings,
            "missing_declarations": self.missing,
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None) -> HeadingDocumentsReport:
    """Read the heading mapping and cross it with the open declarations."""
    mapping = repos.settings.heading_document_kinds()
    if not mapping:
        return HeadingDocumentsReport(rows=())
    open_declarations = []
    for state in OPEN_STATES:
        open_declarations.extend(repos.declarations.all(DeclarationFilter(state=state, limit=limit)))
    rows: list[HeadingDocumentRow] = []
    for code, kinds in sorted(mapping.items()):
        heading = repos.tariff.find_by_code(code)
        if heading is None:
            continue
        carried: list[str] = []
        short: list[str] = []
        for declaration in open_declarations:
            lines = repos.declarations.lines(declaration.id)
            if not any(line.heading_id == heading.id for line in lines):
                continue
            carried.append(declaration.number)
            filed = {document.kind for document in repos.documents.for_declaration(declaration.id)}
            if any(kind not in filed for kind in kinds):
                short.append(declaration.number)
        rows.append(
            HeadingDocumentRow(
                heading=heading.code,
                description=heading.description,
                kinds=kinds,
                open_declarations=len(carried),
                missing_declarations=tuple(sorted(short)),
            )
        )
    rows.sort(key=lambda row: (-len(row.missing_declarations), row.heading))
    return HeadingDocumentsReport(rows=tuple(rows))
