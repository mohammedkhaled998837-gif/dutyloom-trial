"""The declarations that carry the most duty, and how much of the book they are.

Duty by heading answers "what is expensive to import"; this answers "which files matter".
The difference is what a reviewer needs: one declaration with a mis-set freight figure can
carry more duty than a hundred small ones, and a book where the top ten files are most of
the money is a book where checking those ten is the whole job. Each row carries the charge,
its parts, the number of lines and its share of the total.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.store.declarations_repo import DeclarationFilter

TOP_LIMIT = 20


@dataclass(frozen=True)
class DeclarationDuty:
    """One declaration's charge, as it stands now."""

    declaration: str
    trader: str
    duty: Money
    tax: Money
    fees: Money
    total: Money
    lines: int
    share: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "duty": self.duty.format(symbol="$"),
            "tax": self.tax.format(symbol="$"),
            "fees": self.fees.format(symbol="$"),
            "total": self.total.format(symbol="$"),
            "lines": self.lines,
            "share": round(self.share, 4),
        }


@dataclass(frozen=True)
class DutyByDeclarationReport:
    """The biggest files, and the book they sit in."""

    rows: tuple[DeclarationDuty, ...]
    counted: int
    book_total: Money

    @property
    def shown_total(self) -> Money:
        return Money(sum(row.total.cents for row in self.rows))

    @property
    def shown_share(self) -> float:
        if self.book_total.cents == 0:
            return 0.0
        return self.shown_total.cents / self.book_total.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "counted": self.counted,
            "book_total": self.book_total.format(symbol="$"),
            "shown_total": self.shown_total.format(symbol="$"),
            "shown_share": round(self.shown_share, 4),
            "rows": [row.to_dict() for row in self.rows],
        }


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    limit: int = TOP_LIMIT,
) -> DutyByDeclarationReport:
    """The largest charges first, with each one's share of the whole book.

    The latest assessment version is used, because that is what the declaration owes now; a
    superseded version would report a figure the ledger has already replaced. The share is
    computed against the whole book, not against the rows shown, so ``limit`` cannot make a
    small file look like a large part of the total.
    """
    keep = max(1, limit)
    # cap:ok the book is read whole; `limit` only decides how many rows are shown
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=None))
    rows: list[DeclarationDuty] = []
    book_total = 0
    for declaration in declarations:
        versions = repos.assessments.versions(declaration.id)
        if not versions:
            continue
        current = versions[-1]
        book_total += current.total.cents
        trader = repos.traders.get(declaration.trader_id)
        rows.append(
            DeclarationDuty(
                declaration=declaration.number,
                trader=trader.code,
                duty=current.duty,
                tax=current.tax,
                fees=current.fees,
                total=current.total,
                lines=len(repos.assessments.lines(current.id)),
                share=0.0,
            )
        )
    rows.sort(key=lambda row: (-row.total.cents, row.declaration))
    if book_total:
        rows = [
            DeclarationDuty(
                declaration=row.declaration,
                trader=row.trader,
                duty=row.duty,
                tax=row.tax,
                fees=row.fees,
                total=row.total,
                lines=row.lines,
                share=row.total.cents / book_total,
            )
            for row in rows
        ]
    return DutyByDeclarationReport(rows=tuple(rows[:keep]), counted=len(rows), book_total=Money(book_total))
