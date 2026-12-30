"""Draft lines filed under a heading the same goods never used before.

Classification is the part of a declaration the authority argues about most, and the argument is
almost always settled by history: the same goods, described the same way, have been filed under
one heading for years. A line that suddenly claims another heading is either a correction or a
mistake, and the difference is worth knowing before the declaration is lodged rather than after
the assessment is challenged.

The comparison is the trader's own filing, by description, because a description is what the
broker writes when the goods are the same. A description seen only once or twice proves nothing,
so the report asks for a minimum of earlier lines before it will call a heading expected.

Nothing is refused. The report names the line, the heading the goods usually take and how often,
and the broker decides whether this one is the exception.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["ClassificationCheck", "SuspectLine", "build", "normalise"]

#: How many earlier lines a description needs before its heading counts as the expected one.
MIN_SAMPLES = 2


def normalise(description: str) -> str:
    """The description as it is compared: lower case, one space, no edges."""
    return re.sub(r"\s+", " ", description.strip().lower())


@dataclass
class SuspectLine:
    """One draft line filed under a heading its description never took."""

    declaration: str
    trader: str
    description: str
    heading: str
    expected_heading: str
    samples: int
    share_bp: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "description": self.description,
            "heading": self.heading,
            "expected_heading": self.expected_heading,
            "samples": self.samples,
            "expected_share_bp": self.share_bp,
        }


@dataclass
class ClassificationCheck:
    """Every draft line that broke with its description's history."""

    lines: list[SuspectLine] = field(default_factory=list)
    drafts_read: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "drafts": self.drafts_read,
            "flagged": len(self.lines),
            "rows": [line.to_dict() for line in self.lines],
        }


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    min_samples: int = MIN_SAMPLES,
    limit: int | None = None,
) -> ClassificationCheck:
    """Compare every draft line's heading against the heading its description usually takes."""
    history = _history(repos, trader_id=trader_id, limit=limit)
    report = ClassificationCheck()
    drafts = repos.declarations.all(
        DeclarationFilter(trader_id=trader_id, state=DeclarationState.DRAFT, limit=limit)
    )
    report.drafts_read = len(drafts)
    for declaration in drafts:
        _check(repos, report, declaration, history, min_samples)
    report.lines.sort(key=lambda line: (-line.samples, line.declaration))
    return report


def _history(
    repos: Repos, *, trader_id: str | None, limit: int | None
) -> dict[tuple[str, str], Counter[str]]:
    """Which heading each description has been lodged under, per trader."""
    history: dict[tuple[str, str], Counter[str]] = {}
    for declaration in repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit)):
        if declaration.lodged_at is None:
            continue
        for line in repos.declarations.lines(declaration.id):
            key = (declaration.trader_id, normalise(line.description))
            history.setdefault(key, Counter())[line.heading_id] += 1
    return history


def _check(
    repos: Repos,
    report: ClassificationCheck,
    declaration: Declaration,
    history: dict[tuple[str, str], Counter[str]],
    min_samples: int,
) -> None:
    """Add the lines of one draft whose heading is not the one history expects."""
    trader = repos.traders.get(declaration.trader_id).code
    for line in repos.declarations.lines(declaration.id):
        seen = history.get((declaration.trader_id, normalise(line.description)))
        if seen is None or sum(seen.values()) < min_samples:
            continue
        expected, count = seen.most_common(1)[0]
        if expected == line.heading_id:
            continue
        total = sum(seen.values())
        report.lines.append(
            SuspectLine(
                declaration=declaration.number,
                trader=trader,
                description=line.description,
                heading=repos.tariff.get(line.heading_id).code,
                expected_heading=repos.tariff.get(expected).code,
                samples=total,
                share_bp=count * 10_000 // total,
            )
        )
