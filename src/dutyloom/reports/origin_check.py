"""Draft lines claiming an origin the same goods never came from.

Origin decides the rate: a preference claim on goods that were always sourced elsewhere is the
claim an authority refuses and then looks at every earlier declaration for. The same goods,
described the same way, have a history in this book - where they came from, and whether a
certificate backed it - and a line that breaks with that history is worth a second look before it
is lodged, not after the preference is denied.

The history is the trader's own, by description, for the same reason the classification check uses
it: the description is what the broker writes when the goods are the same. A description seen only
once or twice proves nothing, so a minimum of earlier lines is required before an origin counts as
the expected one.

Nothing is refused. The report names the line, the origin it claims, the origin the goods usually
came from, and whether a preference is being claimed on the strength of it.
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

__all__ = ["OriginCheck", "SuspectOrigin", "build", "normalise"]

#: How many earlier lines a description needs before its origin counts as the expected one.
MIN_SAMPLES = 2


def normalise(description: str) -> str:
    """The description as it is compared: lower case, one space, no edges."""
    return re.sub(r"\s+", " ", description.strip().lower())


@dataclass
class SuspectOrigin:
    """One draft line whose origin breaks with how the same goods arrived before."""

    declaration: str
    trader: str
    description: str
    origin: str
    expected_origin: str
    samples: int
    claims_preference: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "description": self.description,
            "origin": self.origin,
            "expected_origin": self.expected_origin,
            "samples": self.samples,
            "claims_preference": self.claims_preference,
        }


@dataclass
class OriginCheck:
    """Every draft line that broke with its description's origin history."""

    lines: list[SuspectOrigin] = field(default_factory=list)
    drafts_read: int = 0

    @property
    def with_preference(self) -> int:
        return sum(1 for line in self.lines if line.claims_preference)

    def to_dict(self) -> dict[str, Any]:
        return {
            "drafts": self.drafts_read,
            "flagged": len(self.lines),
            "with_preference": self.with_preference,
            "rows": [line.to_dict() for line in self.lines],
        }


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    min_samples: int = MIN_SAMPLES,
    limit: int | None = None,
) -> OriginCheck:
    """Compare every draft line's origin against the origin its description usually has."""
    history = _history(repos, trader_id=trader_id, limit=limit)
    report = OriginCheck()
    drafts = repos.declarations.all(
        DeclarationFilter(trader_id=trader_id, state=DeclarationState.DRAFT, limit=limit)
    )
    report.drafts_read = len(drafts)
    for declaration in drafts:
        _check(repos, report, declaration, history, min_samples)
    # A preference claimed on an unusual origin first: that is the one with money attached.
    report.lines.sort(key=lambda line: (not line.claims_preference, -line.samples, line.declaration))
    return report


def _history(
    repos: Repos, *, trader_id: str | None, limit: int | None
) -> dict[tuple[str, str], Counter[str]]:
    """Where each description has come from before, per trader."""
    history: dict[tuple[str, str], Counter[str]] = {}
    for declaration in repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit)):
        if declaration.lodged_at is None:
            continue
        for line in repos.declarations.lines(declaration.id):
            key = (declaration.trader_id, normalise(line.description))
            history.setdefault(key, Counter())[line.origin_country] += 1
    return history


def _check(
    repos: Repos,
    report: OriginCheck,
    declaration: Declaration,
    history: dict[tuple[str, str], Counter[str]],
    min_samples: int,
) -> None:
    """Add the lines of one draft whose origin is not the one history expects."""
    trader = repos.traders.get(declaration.trader_id).code
    for line in repos.declarations.lines(declaration.id):
        seen = history.get((declaration.trader_id, normalise(line.description)))
        if seen is None or sum(seen.values()) < min_samples:
            continue
        expected, _ = seen.most_common(1)[0]
        if expected == line.origin_country:
            continue
        report.lines.append(
            SuspectOrigin(
                declaration=declaration.number,
                trader=trader,
                description=line.description,
                origin=line.origin_country,
                expected_origin=expected,
                samples=sum(seen.values()),
                claims_preference=line.preference_program_id is not None,
            )
        )
