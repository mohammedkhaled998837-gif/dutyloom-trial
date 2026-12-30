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
from datetime import timedelta
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports import amendments, drawback, duty_by_month, exceptions, inspections, methods, voids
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
    exceptions: int | None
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
    """Dated movements and positions through this month. The live task queue has no history."""
    month = duty_by_month.build(repos, window, months=1).months[-1]
    taken = methods.build(repos, window)
    start, end = window.starts_at, window.ends_at
    cancelled = voids.build(repos, since=start, until=end)
    amended = amendments.build(repos, biggest=None, since=start, until=end)
    now = repos.session.clock.now()
    live = start <= now < end
    at = min(now, end - timedelta(microseconds=1))
    held = {
        episode.declaration
        for episode in inspections.build(repos, until=end).episodes
        if episode.released_at is None
    }
    balances = repos.assessments.balances_before(end)
    stuck = Money(
        sum(
            amount.cents
            for aid, amount in balances.items()
            if amount.cents
            and repos.declarations.get(repos.assessments.get(aid).declaration_id).number in held
        )
    )
    closing = sum(
        1
        for claim in repos.drawback.all(limit=None)
        if repos.drawback.state_before(claim, end) in drawback.OPEN
        and drawback.days_left_for(claim, at, repos.session.timezone) <= drawback.CLOSING_DAYS
    )
    return DigestReport(
        window=window,
        charged=month.assessed,
        collected=taken.received,
        outstanding=month.outstanding,
        voids=cancelled.count,
        void_charge=cancelled.charge,
        amendments=amended.amended,
        amendments_delta=amended.net_delta,
        holds=len(held),
        holds_outstanding=stuck,
        exceptions=len(exceptions.build(repos).items) if live else None,
        closing_drawbacks=closing,
    )


__all__ = ["DigestReport", "build"]
