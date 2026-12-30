"""Drawback claims and the window that closes on them.

Duty paid on goods that are later exported can be claimed back, but only inside a window
the authority sets. Miss the window and the money is simply gone - no rejection letter, no
appeal, just a claim that was never filed in time. This report keeps the claims by state
and, more importantly, puts the ones whose window is closing first, with the days left and
the money that would be lost.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, day_of
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.drawback import DrawbackClaim
from dutyloom.spec.enums import DrawbackState

CLOSING_DAYS = 14

SETTLED = frozenset({DrawbackState.PAID, DrawbackState.REJECTED, DrawbackState.WITHDRAWN})
OPEN = frozenset({DrawbackState.DRAFT, DrawbackState.SUBMITTED, DrawbackState.APPROVED})


@dataclass(frozen=True)
class DrawbackLine:
    """One claim that still needs somebody to act."""

    claim: str
    trader: str
    declaration: str
    claim_amount: Money
    state: str
    days_left: int

    @property
    def is_late(self) -> bool:
        return self.days_left < 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim": self.claim,
            "trader": self.trader,
            "declaration": self.declaration,
            "claim_amount": self.claim_amount.format(symbol="$"),
            "state": self.state,
            "days_left": self.days_left,
            "late": self.is_late,
        }


@dataclass(frozen=True)
class StateBucket:
    """Every claim in one state, and what they add up to."""

    state: str
    count: int
    claim_amount: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "count": self.count,
            "claim_amount": self.claim_amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class TraderClaims:
    """One trader's drawback claims, and what is still in play."""

    trader: str
    count: int
    open_count: int
    paid: Money
    at_risk: Money
    soonest_days: int | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "open_count": self.open_count,
            "paid": self.paid.format(symbol="$"),
            "at_risk": self.at_risk.format(symbol="$"),
            "soonest_days": self.soonest_days,
        }


@dataclass(frozen=True)
class ClosingSummary:
    """The closing window as a headline: how many claims, how much money, how many days.

    The list under it can be filtered down to nothing while the summary still says what the
    window holds, so a filtered report never reads as "nothing to do" when the money is simply
    further out than the filter looked.
    """

    days: int
    count: int
    late_count: int
    amount: Money
    soonest_days: int | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "days": self.days,
            "count": self.count,
            "late_count": self.late_count,
            "amount": self.amount.format(symbol="$"),
            "soonest_days": self.soonest_days,
        }


@dataclass(frozen=True)
class DrawbackReport:
    """The states, the claims still in play, and the money at risk of lapsing."""

    buckets: tuple[StateBucket, ...]
    lines: tuple[DrawbackLine, ...]
    as_of: datetime
    traders: tuple[TraderClaims, ...] = ()
    closing_days: int = CLOSING_DAYS

    @property
    def open_count(self) -> int:
        return sum(bucket.count for bucket in self.buckets if bucket.state in _OPEN_VALUES)

    @property
    def paid_amount(self) -> Money:
        return Money(
            sum(
                bucket.claim_amount.cents
                for bucket in self.buckets
                if bucket.state == DrawbackState.PAID.value
            )
        )

    @property
    def at_risk(self) -> Money:
        """Claim money whose window closes within the warning period, late ones included."""
        return self.closing.amount

    @property
    def closing(self) -> ClosingSummary:
        """The claims inside the warning period, and what they are worth.

        Late claims count: a claim whose window shut yesterday is still money somebody has to
        be told about, and leaving it out of the headline is how it goes quiet. ``soonest_days``
        is None when nothing is inside the window at all, so zero keeps meaning "today".
        """
        inside = [line for line in self.lines if line.days_left <= self.closing_days]
        return ClosingSummary(
            days=self.closing_days,
            count=len(inside),
            late_count=sum(1 for line in inside if line.is_late),
            amount=Money(sum(line.claim_amount.cents for line in inside)),
            soonest_days=min((line.days_left for line in inside), default=None),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "open_count": self.open_count,
            "paid_amount": self.paid_amount.format(symbol="$"),
            "at_risk": self.at_risk.format(symbol="$"),
            "closing": self.closing.to_dict(),
            "states": [bucket.to_dict() for bucket in self.buckets],
            "claims": [line.to_dict() for line in self.lines],
            "traders": [row.to_dict() for row in self.traders],
        }


_OPEN_VALUES: frozenset[str] = frozenset(state.value for state in OPEN)


def by_trader_of(
    claims: list[DrawbackClaim],
    now: datetime,
    codes: dict[str, str] | None = None,
    tz: tzinfo = UTC,
) -> tuple[TraderClaims, ...]:
    """Fold the claims per trader, the one with the most money at risk first.

    A drawback claim is a refund of duty already paid on goods that were later exported, and
    the window to claim it is fixed. Per trader is the view that matters for chasing: one
    account with four claims closing this month is one phone call, and ``soonest_days`` is the
    number that call is about. A trader whose claims are all settled has ``soonest_days`` of
    None rather than zero, because zero would read as "closing today".
    """
    grouped: dict[str, list[DrawbackClaim]] = {}
    for claim in claims:
        grouped.setdefault(claim.trader_id, []).append(claim)
    rows = [
        TraderClaims(
            trader=(codes or {}).get(trader_id, trader_id),
            count=len(members),
            open_count=sum(1 for member in members if member.state in OPEN),
            paid=Money(
                sum(member.claim_amount.cents for member in members if member.state is DrawbackState.PAID)
            ),
            at_risk=Money(
                sum(
                    member.claim_amount.cents
                    for member in members
                    if member.state in OPEN and days_left_for(member, now, tz) <= CLOSING_DAYS
                )
            ),
            soonest_days=min(
                (days_left_for(member, now, tz) for member in members if member.state in OPEN),
                default=None,
            ),
        )
        for trader_id, members in grouped.items()
    ]
    rows.sort(key=lambda row: (-row.at_risk.cents, -row.open_count, row.trader))
    return tuple(rows)


def days_left_for(claim: DrawbackClaim, now: datetime, tz: tzinfo = UTC) -> int:
    """Whole desk days until the claim window shuts, negative once it has.

    The window closes at a stored instant, so the day it closes on is the desk's day: a claim
    that shuts at 23:00 in Cairo has hours left, not a day.
    """
    return (day_of(claim.window_end, tz) - day_of(now, tz)).days


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    only_state: DrawbackState | None = None,
    closing_only: bool = False,
    closing_days: int = CLOSING_DAYS,
) -> DrawbackReport:
    """Claims by state, plus the open ones soonest window first.

    ``only_state`` narrows the whole report to one state, which is how somebody checks the
    approved claims that have not been paid. A settled claim - paid or rejected - is counted
    in its bucket and left out of the working list, because nobody has to do anything about
    it. A draft whose window has already passed is kept in the list and shown as late: that is
    the one row somebody has to be told about, and hiding it would make the report agree with
    the ledger and lie to the trader. ``closing_only`` keeps just the claims whose window shuts
    inside the warning period, late ones included: the list somebody works through when there is
    still time to file. ``closing_days`` moves that warning period for this one report, which is
    how somebody widens it to a month before a holiday, or narrows it to the week they are
    actually working; the default stays the module's ``CLOSING_DAYS`` so two reports never
    disagree about what "closing" means unless somebody asked them to.
    """
    now = repos.session.clock.now()
    claims = repos.drawback.all(only_state, limit=None)
    if trader_id is not None:
        claims = [claim for claim in claims if claim.trader_id == trader_id]
    buckets: list[StateBucket] = []
    for state in DrawbackState:
        members = [claim for claim in claims if claim.state is state]
        buckets.append(
            StateBucket(
                state=state.value,
                count=len(members),
                claim_amount=Money(sum(claim.claim_amount.cents for claim in members)),
            )
        )
    lines = [
        _line_for(repos, claim, days_left_for(claim, now, repos.session.timezone))
        for claim in claims
        if claim.state in OPEN
    ]
    if closing_only:
        lines = [line for line in lines if line.days_left <= closing_days]
    lines.sort(key=lambda line: (line.days_left, line.claim))
    return DrawbackReport(
        buckets=tuple(buckets),
        lines=tuple(lines),
        as_of=now,
        closing_days=closing_days,
        traders=by_trader_of(
            claims,
            now,
            {claim.trader_id: repos.traders.get(claim.trader_id).code for claim in claims},
            repos.session.timezone,
        ),
    )


def _line_for(repos: Repos, claim: DrawbackClaim, days_left: int) -> DrawbackLine:
    trader = repos.traders.get(claim.trader_id)
    declaration = repos.declarations.get(claim.declaration_id)
    return DrawbackLine(
        claim=claim.id,
        trader=trader.code,
        declaration=declaration.number,
        claim_amount=claim.claim_amount,
        state=claim.state.value,
        days_left=days_left,
    )


__all__ = [
    "CLOSING_DAYS",
    "ClosingSummary",
    "DrawbackLine",
    "DrawbackReport",
    "StateBucket",
    "TraderClaims",
    "build",
    "by_trader_of",
    "days_left_for",
]
