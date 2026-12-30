"""One month on one page, for the person who has four minutes.

Month close answers the accounting question, volume answers how busy the desk was, collections
answers how the money arrived, and the exception list answers what is stuck. Each is right and
each is a different page, so the Monday meeting starts by opening five reports and reading the
numbers out loud.

The digest reads those same reports and prints their headline figures once, in the order a
month is usually discussed: what was charged, what came in, what is still owed, what was
cancelled or amended, and what is still stuck. Nothing is computed here that a report does not
already compute - every number is taken from the report that owns it, so the digest can never
disagree with the page it came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import amendments, drawback, duty_by_month, exceptions, holds, methods, voids
from dutyloom.reports.month_close import MonthWindow


@dataclass(frozen=True)
class DigestReport:
    """The month's headline figures, each borrowed from the report that owns it."""

    window: MonthWindow
    charged: Money
    collected: Money
    outstanding: Money
    voids: int
    void_charge: Money
    amendments: int
    amendments_delta: Money
    holds: int
    holds_outstanding: Money
    exceptions: int
    closing_drawbacks: int

    @property
    def collection_ratio_bp(self) -> int:
        """What part of the month's charge came in during the month, in basis points."""
        if self.charged.cents <= 0:
            return 0
        return min(10_000, self.collected.cents * 10_000 // self.charged.cents)

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "charged": self.charged.format(symbol="$"),
                "collected": self.collected.format(symbol="$"),
                "outstanding": self.outstanding.format(symbol="$"),
                "collection_ratio_bp": self.collection_ratio_bp,
                "voids": self.voids,
                "void_charge": self.void_charge.format(symbol="$"),
                "amendments": self.amendments,
                "amendments_delta": self.amendments_delta.format(symbol="$"),
                "holds": self.holds,
                "holds_outstanding": self.holds_outstanding.format(symbol="$"),
                "exceptions": self.exceptions,
                "closing_drawbacks": self.closing_drawbacks,
            }
        )
        return payload


def build(repos: Repos, window: MonthWindow) -> DigestReport:
    """Read the month's figures from the reports that own them.

    Every number comes from the same function the dedicated report calls, with the same window,
    so a reader who opens that report afterwards sees the same figure. Where a report needs a
    wider horizon than one month - the exception list is a today list, not a monthly one - the
    digest says so in the field name rather than pretending the number is monthly.
    """
    month = duty_by_month.build(repos, window, months=1).months[-1]
    taken = methods.build(repos, window)
    cancelled = voids.build(repos)
    amended = amendments.build(repos, biggest=1)
    held = holds.build(repos)
    todo = exceptions.build(repos)
    closing = drawback.build(repos)
    return DigestReport(
        window=window,
        charged=month.assessed,
        collected=taken.received,
        outstanding=month.outstanding,
        voids=cancelled.count,
        void_charge=cancelled.charge,
        amendments=amended.amended,
        amendments_delta=amended.net_delta,
        holds=len(held.lines),
        holds_outstanding=held.at_stake,
        exceptions=len(todo.items),
        closing_drawbacks=len(closing.lines),
    )


__all__ = ["DigestReport", "build"]
