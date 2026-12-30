"""Which restricted headings a trader cannot lodge today, because no licence covers them.

A restricted heading needs a licence from the named authority, held by the trader and valid on the
day of lodgement. The licence register answers what a trader holds; nothing answered what they do
not hold, which is the question that stops a declaration at the desk: the goods arrive, the line is
written, and the licence turns out to have lapsed last month.

The report is a matrix with the gaps named. Every trader is crossed with every restricted heading in
the schedule, and a pair with no licence valid today is a row - with the licence that exists but
does not cover today called out, because "expired" and "never held" are different phone calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.store.tariff_repo import HeadingFilter
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class LicenceGap:
    """One trader, one restricted heading, and why they cannot lodge it today."""

    trader: str
    heading: str
    description: str
    authority: str
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "heading": self.heading,
            "description": self.description,
            "authority": self.authority,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class TraderGap:
    """One trader's gaps, counted."""

    trader: str
    gaps: int
    restricted_headings: int

    @property
    def covered(self) -> int:
        return self.restricted_headings - self.gaps

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "gaps": self.gaps,
            "restricted_headings": self.restricted_headings,
            "covered": self.covered,
        }


@dataclass(frozen=True)
class LicenceGapReport:
    """The gaps, per trader first, then each one named."""

    as_of: date
    traders: tuple[TraderGap, ...]
    rows: tuple[LicenceGap, ...]

    @property
    def gaps(self) -> int:
        return len(self.rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "gaps": self.gaps,
            "traders": [trader.to_dict() for trader in self.traders],
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None) -> LicenceGapReport:
    """Every trader crossed with every restricted heading, the uncovered pairs named."""
    today = repos.today()
    restricted = repos.tariff.all(HeadingFilter(restricted=True, limit=limit))
    traders = repos.traders.all(TraderFilter(limit=limit))
    rows: list[LicenceGap] = []
    per_trader: list[TraderGap] = []
    for trader in traders:
        gaps = 0
        for heading in restricted:
            if repos.licences.valid_for(trader.id, heading.id, today) is not None:
                continue
            gaps += 1
            rows.append(
                LicenceGap(
                    trader=trader.code,
                    heading=heading.code,
                    description=heading.description,
                    authority=heading.licence_authority or "",
                    reason=_reason_for(repos, trader.id, heading.id, today),
                )
            )
        per_trader.append(TraderGap(trader=trader.code, gaps=gaps, restricted_headings=len(restricted)))
    per_trader.sort(key=lambda row: (-row.gaps, row.trader))
    return LicenceGapReport(as_of=today, traders=tuple(per_trader), rows=tuple(rows))


def _reason_for(repos: Repos, trader_id: str, heading_id: str, today: date) -> str:
    """Why there is no usable licence: none at all, or one that does not cover today."""
    held = [
        licence for licence in repos.licences.all(trader_id, limit=None) if licence.heading_id == heading_id
    ]
    if not held:
        return "no licence held"
    revoked = [licence for licence in held if licence.is_revoked]
    if revoked:
        latest = max(revoked, key=lambda licence: licence.period.end)
        return f"licence {latest.reference} was revoked"
    last = max(held, key=lambda licence: licence.period.end)
    if last.period.end < today:
        return f"licence {last.reference} expired on {last.period.end.isoformat()}"
    if last.period.start > today:
        return f"licence {last.reference} starts on {last.period.start.isoformat()}"
    return f"licence {last.reference} does not cover today"


__all__ = ["LicenceGap", "LicenceGapReport", "TraderGap", "build"]
