"""Every reason the ledger writes down, in one list.

Four different tables carry free text explaining a decision: a hold says why the goods are
stopped, a void says why the declaration left the book, a write-off says why the debt was
abandoned, and a dispute says what the client is arguing about. Each has its own report, and
each report is read by a different person on a different day, so the same sentence can be
typed four times before anybody notices it is the same sentence.

This report is the one place they meet. It folds the reasons from all four by the same rule
the individual reports use - case and repeated whitespace collapsed, the words kept - and
counts them per source, with the money each one is holding. Nothing is netted across sources:
a hold and a write-off are not the same fact, and the row says which is which.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC, format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.write_offs import reason_of
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

HOLDS = "hold"
VOIDS = "void"
WRITE_OFFS = "write_off"
DISPUTES = "dispute"
SOURCES = (HOLDS, VOIDS, WRITE_OFFS, DISPUTES)

#: The floor of a window with no start. A ledger does not go back before 1970, and a
#: sentinel datetime would only make the query harder to read.
FLOOR = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class ReasonRow:
    """One reason as one source wrote it, and what it is holding."""

    source: str
    reason: str
    count: int
    amount: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "reason": self.reason,
            "count": self.count,
            "amount": self.amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class ReasonIndexReport:
    """The reasons across every source, the ones repeated most first."""

    since: datetime | None
    until: datetime | None
    rows: tuple[ReasonRow, ...]

    def count_for(self, source: str) -> int:
        return sum(row.count for row in self.rows if row.source == source)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "sources": {source: self.count_for(source) for source in SOURCES},
            "rows": [row.to_dict() for row in self.rows],
        }


def _in_window(moment: datetime, since: datetime | None, until: datetime | None) -> bool:
    """Whether a moment falls inside an optional window."""
    after_start = since is None or moment >= since
    before_end = until is None or moment <= until
    return after_start and before_end


def collect(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None
) -> list[tuple[str, str | None, Money]]:
    """Every (source, raw reason, amount) the four tables hold inside the window.

    The amount is what the decision is holding, in the units that source already reports:
    the outstanding balance behind a hold, the charge that left the book with a void, the
    abandoned amount of a write-off, and the total of the assessment being argued about.
    """
    found: list[tuple[str, str | None, Money]] = []
    for declaration in repos.declarations.all(DeclarationFilter(state=DeclarationState.ON_HOLD, limit=None)):
        moment = declaration.held_at or declaration.created_at
        if not _in_window(moment, since, until):
            continue
        assessment = repos.assessments.current_for_declaration(declaration.id)
        amount = assessment.total if assessment else Money.zero()
        found.append((HOLDS, declaration.hold_reason, amount))

    for declaration in repos.declarations.all(DeclarationFilter(state=DeclarationState.VOID, limit=None)):
        if not _in_window(declaration.updated_at, since, until):
            continue
        versions = repos.assessments.versions(declaration.id)
        found.append((VOIDS, declaration.void_reason, versions[-1].total if versions else Money.zero()))

    written = repos.write_offs.in_window(start=since or FLOOR, end=until or repos.session.clock.now())
    for row in written:
        found.append((WRITE_OFFS, row.reason, row.amount))

    for dispute in [*repos.disputes.all_open(), *repos.disputes.settled(since=since, until=until)]:
        moment = dispute.resolved_at or dispute.opened_at
        if not _in_window(moment, since, until):
            continue
        found.append((DISPUTES, dispute.reason, repos.assessments.get(dispute.assessment_id).total))
    return found


def fold(entries: list[tuple[str, str | None, Money]]) -> tuple[ReasonRow, ...]:
    """Fold the collected reasons into one row per source and reason."""
    counts: dict[tuple[str, str], int] = {}
    amounts: dict[tuple[str, str], int] = {}
    labels: dict[tuple[str, str], str] = {}
    for source, raw, amount in entries:
        key = (source, reason_of(raw))
        labels.setdefault(key, " ".join((raw or "").split()) or key[1])
        counts[key] = counts.get(key, 0) + 1
        amounts[key] = amounts.get(key, 0) + amount.cents
    rows = [
        ReasonRow(source=key[0], reason=labels[key], count=counts[key], amount=Money(amounts[key]))
        for key in counts
    ]
    return tuple(sorted(rows, key=lambda row: (-row.count, -row.amount.cents, row.source, row.reason)))


def build(repos: Repos, *, since: datetime | None = None, until: datetime | None = None) -> ReasonIndexReport:
    """The reason index for the window, most repeated first."""
    return ReasonIndexReport(since=since, until=until, rows=fold(collect(repos, since=since, until=until)))


__all__ = [
    "DISPUTES",
    "HOLDS",
    "SOURCES",
    "VOIDS",
    "WRITE_OFFS",
    "ReasonIndexReport",
    "ReasonRow",
    "build",
    "collect",
    "fold",
]
