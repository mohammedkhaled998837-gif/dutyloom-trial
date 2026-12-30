"""Refund claims: what was asked back, what was refused, and what has actually left.

An overpayment is only half a story. The ledger knows the money came in twice, but the
question a trader asks is when it goes back out - so this report keeps the whole life of a
claim in one place: how much is waiting on us, how much was refused, and how much has been
paid, with the age of the oldest claim that nobody has decided yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.write_offs import reason_of
from dutyloom.spec.enums import RefundState
from dutyloom.spec.refunds import RefundClaim


@dataclass(frozen=True)
class RefundLine:
    """One claim, with the declaration it came from."""

    claim: str
    trader: str
    declaration: str
    amount: Money
    state: str
    age_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim": self.claim,
            "trader": self.trader,
            "declaration": self.declaration,
            "amount": self.amount.format(symbol="$"),
            "state": self.state,
            "age_days": self.age_days,
        }


@dataclass(frozen=True)
class StateBucket:
    """Every claim in one state, and what they add up to."""

    state: str
    count: int
    amount: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "count": self.count,
            "amount": self.amount.format(symbol="$"),
        }


@dataclass(frozen=True)
class ReasonBucket:
    """Every claim opened for the same stated reason, and what they add up to."""

    reason: str
    count: int
    amount: Money
    paid: Money
    refused: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "count": self.count,
            "amount": self.amount.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "refused": self.refused,
        }


@dataclass(frozen=True)
class TraderClaims:
    """One trader's claims, and where the money stands."""

    trader: str
    count: int
    open_count: int
    paid: Money
    refused: int
    claimed: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "open_count": self.open_count,
            "paid": self.paid.format(symbol="$"),
            "refused": self.refused,
            "claimed": self.claimed.format(symbol="$"),
        }


@dataclass(frozen=True)
class RefundReport:
    """The states in lifecycle order, plus the open claims that are waiting."""

    buckets: tuple[StateBucket, ...]
    lines: tuple[RefundLine, ...]
    as_of: datetime
    reasons: tuple[ReasonBucket, ...] = ()
    refusals: tuple[ReasonBucket, ...] = ()
    traders: tuple[TraderClaims, ...] = ()

    @property
    def open_count(self) -> int:
        return sum(bucket.count for bucket in self.buckets if bucket.state in _OPEN_STATES)

    @property
    def open_amount(self) -> Money:
        return Money(sum(bucket.amount.cents for bucket in self.buckets if bucket.state in _OPEN_STATES))

    @property
    def paid_amount(self) -> Money:
        return Money(
            sum(bucket.amount.cents for bucket in self.buckets if bucket.state == RefundState.PAID.value)
        )

    @property
    def oldest_open_days(self) -> int:
        return max((line.age_days for line in self.lines), default=0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "open_count": self.open_count,
            "open_amount": self.open_amount.format(symbol="$"),
            "paid_amount": self.paid_amount.format(symbol="$"),
            "oldest_open_days": self.oldest_open_days,
            "states": [bucket.to_dict() for bucket in self.buckets],
            "open_claims": [line.to_dict() for line in self.lines],
            "reasons": [bucket.to_dict() for bucket in self.reasons],
            "refusals": [bucket.to_dict() for bucket in self.refusals],
            "traders": [row.to_dict() for row in self.traders],
        }


_OPEN_STATES: frozenset[str] = frozenset(
    {RefundState.OPEN.value, RefundState.SUBMITTED.value, RefundState.APPROVED.value}
)


def reasons_of(claims: list[RefundClaim]) -> tuple[ReasonBucket, ...]:
    """Fold the claims by the reason the overpayment was explained with.

    The reason is free text typed when the claim was opened, so it goes through the same fold
    the write-off reasons use: case and repeated whitespace collapsed, the words kept. The
    money is carried twice on purpose - what was claimed and what has actually been paid back -
    because a reason that keeps being claimed and never paid is a process nobody has noticed,
    and one number could not say that. ``refused`` counts the claims that were turned down.
    """
    buckets: dict[str, list[RefundClaim]] = {}
    labels: dict[str, str] = {}
    for claim in claims:
        key = reason_of(claim.reason)
        labels.setdefault(key, " ".join((claim.reason or "").split()) or key)
        buckets.setdefault(key, []).append(claim)
    rows = [
        ReasonBucket(
            reason=labels[key],
            count=len(items),
            amount=Money(sum(item.amount.cents for item in items)),
            paid=Money(sum(item.amount.cents for item in items if item.state is RefundState.PAID)),
            refused=sum(1 for item in items if item.state is RefundState.REJECTED),
        )
        for key, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.count, -row.amount.cents, row.reason)))


def by_trader(claims: list[RefundClaim], codes: dict[str, str] | None = None) -> tuple[TraderClaims, ...]:
    """Fold the claims per trader, the one with the most waiting first.

    A trader with three open claims is one conversation, and ``claimed`` says how much of their
    money is sitting with the authority while ``paid`` says how much has come back. Sorted by
    what is still open rather than what was asked for: a settled claim is history, and the list
    is read to decide who to answer today.
    """
    buckets: dict[str, list[RefundClaim]] = {}
    for claim in claims:
        buckets.setdefault(claim.trader_id, []).append(claim)
    rows = [
        TraderClaims(
            trader=(codes or {}).get(trader_id, trader_id),
            count=len(members),
            open_count=sum(1 for member in members if member.is_open),
            paid=Money(sum(member.amount.cents for member in members if member.state is RefundState.PAID)),
            refused=sum(1 for member in members if member.state is RefundState.REJECTED),
            claimed=Money(sum(member.amount.cents for member in members)),
        )
        for trader_id, members in buckets.items()
    ]
    rows.sort(key=lambda row: (-row.open_count, -row.claimed.cents, row.trader))
    return tuple(rows)


def refusals_of(claims: list[RefundClaim]) -> tuple[ReasonBucket, ...]:
    """Fold the refused claims by the note the decision was written with.

    A refusal is the only place the ledger says why a trader did not get their money back, and
    it is free text, so it goes through the same fold. The rows carry the money that was asked
    for and refused rather than paid: ``paid`` stays zero here, and a reader who wants the
    refunded side has ``reasons_of`` for it.
    """
    refused = [claim for claim in claims if claim.state is RefundState.REJECTED]
    buckets: dict[str, list[RefundClaim]] = {}
    labels: dict[str, str] = {}
    for claim in refused:
        key = reason_of(claim.decision_note)
        labels.setdefault(key, " ".join((claim.decision_note or "").split()) or key)
        buckets.setdefault(key, []).append(claim)
    rows = [
        ReasonBucket(
            reason=labels[key],
            count=len(items),
            amount=Money(sum(item.amount.cents for item in items)),
            paid=Money.zero(),
            refused=len(items),
        )
        for key, items in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.count, -row.amount.cents, row.reason)))


def build(repos: Repos, *, trader_id: str | None = None) -> RefundReport:
    """Every claim grouped by state, plus the open ones oldest first.

    A rejected claim stays in its bucket - it is money the trader asked for and did not
    get, which is exactly the number an argument starts from - but it never appears in the
    open list, because nobody has to act on it.
    """
    now = repos.session.clock.now()
    claims = repos.refunds.all(trader_id=trader_id)
    buckets: list[StateBucket] = []
    for state in RefundState:
        members = [claim for claim in claims if claim.state is state]
        buckets.append(
            StateBucket(
                state=state.value,
                count=len(members),
                amount=Money(sum(claim.amount.cents for claim in members)),
            )
        )
    lines = [_line_for(repos, claim, now) for claim in claims if claim.is_open]
    lines.sort(key=lambda line: (-line.age_days, line.claim))
    return RefundReport(
        buckets=tuple(buckets),
        lines=tuple(lines),
        as_of=now,
        reasons=reasons_of(claims),
        refusals=refusals_of(claims),
        traders=by_trader(
            claims, {claim.trader_id: repos.traders.get(claim.trader_id).code for claim in claims}
        ),
    )


def _line_for(repos: Repos, claim: RefundClaim, now: datetime) -> RefundLine:
    trader = repos.traders.get(claim.trader_id)
    assessment = repos.assessments.get(claim.assessment_id)
    declaration = repos.declarations.get(assessment.declaration_id).number
    return RefundLine(
        claim=claim.id,
        trader=trader.code,
        declaration=declaration,
        amount=claim.amount,
        state=claim.state.value,
        age_days=elapsed_days(claim.opened_at, now, repos.session.timezone),
    )


__all__ = [
    "ReasonBucket",
    "RefundLine",
    "RefundReport",
    "StateBucket",
    "TraderClaims",
    "build",
    "by_trader",
    "reasons_of",
    "refusals_of",
]
