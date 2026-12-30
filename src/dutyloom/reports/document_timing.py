"""Whether the papers were on the file when the declaration went in.

A declaration is lodged with its invoice, its bill of lading and whatever the heading asks for,
and the desk checks them at the time. A paper filed afterwards is a paper that was not there
when the entry was made - sometimes harmless, often the thing an audit asks about - and a
declaration lodged with no papers at all is the one nobody will be able to check.

The report reads the two timestamps that already exist, the day the declaration was lodged and
the instant each document was filed, and puts them side by side. It does not decide what is
acceptable: it names the declarations where the papers came late and the ones where they are
missing, and leaves the judgement to the broker who knows the file.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.spec.common import instant_of, int_of, optional_instant_of, text_of


@dataclass(frozen=True)
class LodgedDocumentRow:
    """One lodged declaration, and how its papers sit against the day it went in."""

    declaration: str
    trader: str
    state: str
    lodged_at: datetime
    documents: int
    first_filed_at: datetime | None
    last_filed_at: datetime | None
    filed_late: int

    @property
    def no_documents(self) -> bool:
        return self.documents == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "state": self.state,
            "lodged_at": format_instant(self.lodged_at),
            "documents": self.documents,
            "first_filed_at": None if self.first_filed_at is None else format_instant(self.first_filed_at),
            "last_filed_at": None if self.last_filed_at is None else format_instant(self.last_filed_at),
            "filed_late": self.filed_late,
            "no_documents": self.no_documents,
        }


@dataclass(frozen=True)
class DocumentTimingReport:
    """The lodged declarations whose papers came late or never came."""

    lodged: int
    rows: tuple[LodgedDocumentRow, ...]

    @property
    def missing(self) -> int:
        return sum(1 for row in self.rows if row.no_documents)

    @property
    def late(self) -> int:
        return sum(1 for row in self.rows if row.filed_late > 0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "lodged": self.lodged,
            "missing_papers": self.missing,
            "papers_filed_late": self.late,
            "rows": [row.to_dict() for row in self.rows],
        }


def _instant(row: Any, key: str) -> datetime:
    """One instant column, read the way every repo reads one."""
    return instant_of(row, key)


def build(repos: Repos, *, limit: int | None = None) -> DocumentTimingReport:
    """Read every lodged declaration and keep the ones with a paper problem."""
    rows: list[LodgedDocumentRow] = []
    lodged = 0
    for raw in repos.documents.timing_for_lodged(limit=limit):
        lodged += 1
        row = LodgedDocumentRow(
            declaration=text_of(raw, "declaration"),
            trader=text_of(raw, "trader"),
            state=text_of(raw, "state"),
            lodged_at=_instant(raw, "lodged_at"),
            documents=int_of(raw, "documents"),
            first_filed_at=optional_instant_of(raw, "first_filed_at"),
            last_filed_at=optional_instant_of(raw, "last_filed_at"),
            filed_late=int_of(raw, "filed_late") if raw["filed_late"] is not None else 0,
        )
        if row.no_documents or row.filed_late > 0:
            rows.append(row)
    rows.sort(key=lambda row: (not row.no_documents, -row.filed_late, row.declaration))
    return DocumentTimingReport(lodged=lodged, rows=tuple(rows))
