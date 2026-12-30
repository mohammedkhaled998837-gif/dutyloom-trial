"""Draft lines priced well under what the same heading has cost before.

Undervaluation is the first thing an authority looks for, and a broker is the one who answers for
it: a client's invoice that is far below every earlier consignment of the same goods is either a
bargain, a mistake in the unit, or a number somebody would rather not explain. Catching it before
lodgement is worth more than arguing about it afterwards.

The comparison is the trader's own history for the same heading - their prices, not the world's -
because a wholesaler and a boutique buy the same code at different prices, and the median of one is
not a standard for the other. A heading with fewer than a handful of earlier lines is left alone:
a median of two is not a standard either.

Nothing is refused here. The report names the line, the median it fell below and by how much, and
the broker decides whether the invoice needs a second look.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["PriceCheck", "PricedLine", "build"]

#: How many earlier lines a heading needs before its median means anything.
MIN_SAMPLES = 3


def median(cents: list[int]) -> int:
    """The middle price of a set, with even counts averaging the two middle values."""
    if not cents:
        return 0
    ordered = sorted(cents)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


@dataclass
class PricedLine:
    """One draft line that sits under its heading's history."""

    declaration: str
    trader: str
    heading: str
    description: str
    price: Money
    reference: Money
    samples: int

    @property
    def deviation_bp(self) -> int:
        if self.reference.cents <= 0:
            return 0
        return int((self.reference.cents - self.price.cents) * 10_000 // self.reference.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "heading": self.heading,
            "description": self.description,
            "price": self.price.format(symbol="$"),
            "median": self.reference.format(symbol="$"),
            "below_median_bp": self.deviation_bp,
            "samples": self.samples,
        }


@dataclass
class PriceCheck:
    """The draft lines that fell below their heading's history, deepest first."""

    lines: list[PricedLine] = field(default_factory=list)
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
    threshold_bp: int = 2500,
    trader_id: str | None = None,
    heading_code: str | None = None,
    min_samples: int = MIN_SAMPLES,
    limit: int | None = None,
) -> PriceCheck:
    """Compare every draft line against the trader's earlier prices for its heading."""
    if threshold_bp <= 0 or threshold_bp >= 10_000:
        raise ValueError("threshold must be between 1 and 9999 basis points")
    heading_id = None
    if heading_code is not None:
        heading = repos.tariff.find_by_code(heading_code)
        if heading is None:
            raise LookupError(f"no heading with code {heading_code!r}")
        heading_id = heading.id
    history = _history(repos, trader_id=trader_id, heading_id=heading_id, limit=limit)
    report = PriceCheck()
    drafts = repos.declarations.all(
        DeclarationFilter(trader_id=trader_id, state=DeclarationState.DRAFT, limit=limit)
    )
    report.drafts_read = len(drafts)
    for declaration in drafts:
        _check(repos, report, declaration, history, threshold_bp, heading_id, min_samples)
    report.lines.sort(key=lambda line: -line.deviation_bp)
    return report


def _history(
    repos: Repos, *, trader_id: str | None, heading_id: str | None, limit: int | None
) -> dict[tuple[str, str], list[int]]:
    """Every price already lodged, per trader and heading."""
    prices: dict[tuple[str, str], list[int]] = {}
    for declaration in repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit)):
        if declaration.lodged_at is None:
            continue
        for line in repos.declarations.lines(declaration.id):
            if heading_id is not None and line.heading_id != heading_id:
                continue
            prices.setdefault((declaration.trader_id, line.heading_id), []).append(line.unit_price.cents)
    return prices


def _check(
    repos: Repos,
    report: PriceCheck,
    declaration: Declaration,
    history: dict[tuple[str, str], list[int]],
    threshold_bp: int,
    heading_id: str | None,
    min_samples: int,
) -> None:
    """Add the lines of one draft that sit under their heading's median."""
    trader = repos.traders.get(declaration.trader_id).code
    for line in repos.declarations.lines(declaration.id):
        if heading_id is not None and line.heading_id != heading_id:
            continue
        seen = history.get((declaration.trader_id, line.heading_id), [])
        if len(seen) < min_samples:
            continue
        reference = median(seen)
        if reference <= 0 or line.unit_price.cents >= reference:
            continue
        below = (reference - line.unit_price.cents) * 10_000 // reference
        if below < threshold_bp:
            continue
        report.lines.append(
            PricedLine(
                declaration=declaration.number,
                trader=trader,
                heading=repos.tariff.get(line.heading_id).code,
                description=line.description,
                price=line.unit_price,
                reference=Money(reference),
                samples=len(seen),
            )
        )
