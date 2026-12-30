"""Which declarations are waiting on a document the desk asks for.

The papers a declaration is lodged with are filed one at a time, and the declaration that is
missing its invoice is the one that will be refused at the desk tomorrow. The readiness check
answers that question for one declaration at a time; this report answers it for the book, so
the missing papers can be collected in one pass instead of discovered one refusal at a time.

Only declarations still being put together are reported - a draft or an amended declaration.
Once a declaration is lodged, the papers it went with are the record of what was presented,
and a document missing from a lodged declaration is a finding about the file, not a task.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.spec.declarations import EDITABLE_STATES
from dutyloom.store.declarations_repo import DeclarationFilter

OPEN_STATES = EDITABLE_STATES


@dataclass(frozen=True)
class DocumentGap:
    """One declaration, the papers it has, and the ones it is waiting for."""

    declaration: str
    state: str
    trader: str
    filed: tuple[str, ...]
    missing: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "state": self.state,
            "trader": self.trader,
            "filed": list(self.filed),
            "missing": list(self.missing),
        }


@dataclass(frozen=True)
class DocumentGapReport:
    """Every open declaration missing a required document, and what is demanded."""

    required: tuple[str, ...]
    checked: int
    rows: tuple[DocumentGap, ...]

    @property
    def gaps(self) -> int:
        return len(self.rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "required": list(self.required),
            "checked": self.checked,
            "gaps": self.gaps,
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None) -> DocumentGapReport:
    """Cross every open declaration with the documents this regime asks for."""
    required = repos.settings.required_document_kinds()
    by_heading = repos.settings.heading_document_kinds()
    if not required and not by_heading:
        return DocumentGapReport(required=(), checked=0, rows=())
    rows: list[DocumentGap] = []
    checked = 0
    for state in OPEN_STATES:
        for declaration in repos.declarations.all(DeclarationFilter(state=state, limit=limit)):
            checked += 1
            filed = tuple(
                sorted({document.kind for document in repos.documents.for_declaration(declaration.id)})
            )
            wanted = set(required)
            if by_heading:
                lines = repos.declarations.lines(declaration.id)
                headings = repos.tariff.require_many([line.heading_id for line in lines]) if lines else {}
                for heading in headings.values():
                    wanted.update(by_heading.get(heading.code, ()))
            missing = tuple(sorted(kind for kind in wanted if kind not in filed))
            if not missing:
                continue
            rows.append(
                DocumentGap(
                    declaration=declaration.number,
                    state=declaration.state.value,
                    trader=repos.traders.get(declaration.trader_id).code,
                    filed=filed,
                    missing=missing,
                )
            )
    rows.sort(key=lambda row: (row.declaration, row.trader))
    return DocumentGapReport(required=required, checked=checked, rows=tuple(rows))
