"""The documents filed in a period, as a register rather than a list.

The desk files a paper with a declaration and forgets it; the question that comes later is
"what did we file in March, and with what" - from the authority asking for the certificate
behind an entry, or from the broker checking that the invoices they were given are the ones
they filed. The register answers it by kind, with the trader and the declaration each paper
belongs to, and it counts what it read, so a period with nothing in it says so plainly.

The counts are by kind because that is how a desk audits itself: twelve invoices for eleven
declarations is a paper filed twice under two references, and no certificate at all is the
thing the authority asks about first.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.spec.common import instant_of, text_of
from dutyloom.store.sql import require_window


@dataclass(frozen=True)
class FiledDocument:
    """One document filed in the period, with the paper trail behind it."""

    kind: str
    reference: str
    declaration: str
    trader: str
    issued_on: str | None
    filed_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "reference": self.reference,
            "declaration": self.declaration,
            "trader": self.trader,
            "issued_on": self.issued_on,
            "filed_at": format_instant(self.filed_at),
        }


@dataclass(frozen=True)
class KindTotal:
    """How many documents of one kind were filed, and how far they reach."""

    kind: str
    documents: int
    declarations: int
    traders: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "documents": self.documents,
            "declarations": self.declarations,
            "traders": self.traders,
        }


@dataclass(frozen=True)
class DocumentRegister:
    """Every document filed in a period, with the counts a desk audits itself by."""

    start: datetime
    end: datetime
    documents: tuple[FiledDocument, ...]
    kinds: tuple[KindTotal, ...]

    @property
    def total(self) -> int:
        return len(self.documents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "from": format_instant(self.start),
            "to": format_instant(self.end),
            "documents": self.total,
            "kinds": [kind.to_dict() for kind in self.kinds],
            "rows": [document.to_dict() for document in self.documents],
        }


def build(repos: Repos, *, start: datetime, end: datetime, limit: int | None = None) -> DocumentRegister:
    """Read the documents filed between two instants and count them by kind."""
    require_window(start, end)
    raw = repos.documents.in_window(start=format_instant(start), end=format_instant(end), limit=limit)
    documents = tuple(
        FiledDocument(
            kind=text_of(row, "kind"),
            reference=text_of(row, "reference"),
            declaration=text_of(row, "declaration"),
            trader=text_of(row, "trader"),
            issued_on=None if row["issued_on"] is None else text_of(row, "issued_on"),
            filed_at=instant_of(row, "created_at"),
        )
        for row in raw
    )
    by_kind: dict[str, tuple[int, set[str], set[str]]] = {}
    for document in documents:
        count, declarations, traders = by_kind.get(document.kind, (0, set(), set()))
        declarations.add(document.declaration)
        traders.add(document.trader)
        by_kind[document.kind] = (count + 1, declarations, traders)
    kinds = tuple(
        sorted(
            (
                KindTotal(
                    kind=kind,
                    documents=count,
                    declarations=len(declarations),
                    traders=len(traders),
                )
                for kind, (count, declarations, traders) in by_kind.items()
            ),
            key=lambda row: (-row.documents, row.kind),
        )
    )
    return DocumentRegister(start=start, end=end, documents=documents, kinds=kinds)
