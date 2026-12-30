"""Interest waivers: what is standing, what ran out, and what it is worth.

The waivers are decisions, so the report about them is a report about judgement rather than
money: how much interest the broker has decided not to charge, which decisions are still
running, and which ones lapsed on their own date. That last list is the useful one - a waiver
nobody renewed is a charge that has quietly started again, and the trader has not been told.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import interest_for
from dutyloom.money import Money
from dutyloom.reports.write_offs import reason_of
from dutyloom.store.waivers_repo import InterestWaiver

STANDING = "standing"
EXPIRED = "expired"
REVOKED = "revoked"


@dataclass(frozen=True)
class WaiverLine:
    """One decision, the money behind it, and whether it still stands."""

    declaration: str
    trader: str
    reason: str
    waived_by: str
    waived_at: datetime
    expires_on: date | None
    state: str
    held_back: Money = field(default_factory=Money.zero)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "reason": self.reason,
            "waived_by": self.waived_by,
            "waived_at": self.waived_at.isoformat(),
            "expires_on": self.expires_on.isoformat() if self.expires_on else None,
            "state": self.state,
            "held_back": self.held_back.format(symbol="$"),
        }


@dataclass(frozen=True)
class TraderWaivers:
    """One trader's decisions, added up."""

    trader: str
    standing: int
    expired: int
    revoked: int
    held_back: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "standing": self.standing,
            "expired": self.expired,
            "revoked": self.revoked,
            "held_back": self.held_back.format(symbol="$"),
        }


@dataclass(frozen=True)
class ReasonLine:
    """One stated ground for waiving interest, and what it costs while it stands."""

    reason: str
    count: int
    standing: int
    held_back: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "count": self.count,
            "standing": self.standing,
            "held_back": self.held_back.format(symbol="$"),
        }


@dataclass(frozen=True)
class AuthorityLine:
    """One person who granted waivers, and what their decisions still cost."""

    waived_by: str
    count: int
    standing: int
    held_back: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "waived_by": self.waived_by,
            "count": self.count,
            "standing": self.standing,
            "held_back": self.held_back.format(symbol="$"),
        }


@dataclass(frozen=True)
class MonthWaivers:
    """One month of waiver decisions and what they still cost."""

    month: str
    count: int
    standing: int
    held_back: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "count": self.count,
            "standing": self.standing,
            "held_back": self.held_back.format(symbol="$"),
        }


@dataclass(frozen=True)
class WaiverReport:
    """The decisions, newest first, with the money each one covers."""

    lines: tuple[WaiverLine, ...]
    as_of: datetime
    months: tuple[MonthWaivers, ...] = ()

    def _of_state(self, state: str) -> tuple[WaiverLine, ...]:
        return tuple(line for line in self.lines if line.state == state)

    @property
    def standing(self) -> int:
        return len(self._of_state(STANDING))

    @property
    def expired(self) -> int:
        return len(self._of_state(EXPIRED))

    @property
    def revoked(self) -> int:
        return len(self._of_state(REVOKED))

    @property
    def held_back(self) -> Money:
        """Interest the standing decisions are keeping off the books right now."""
        return Money(sum(line.held_back.cents for line in self._of_state(STANDING)))

    @property
    def by_trader(self) -> tuple[TraderWaivers, ...]:
        """The same decisions, added up per trader, most money held back first.

        A broker renewing waivers works an account at a time, not a row at a time: this says
        which trader's goodwill is worth the most and how much of it has already lapsed.
        """
        grouped: dict[str, list[WaiverLine]] = {}
        for line in self.lines:
            grouped.setdefault(line.trader, []).append(line)
        rows = [
            TraderWaivers(
                trader=trader,
                standing=sum(1 for line in members if line.state == STANDING),
                expired=sum(1 for line in members if line.state == EXPIRED),
                revoked=sum(1 for line in members if line.state == REVOKED),
                held_back=Money(sum(line.held_back.cents for line in members if line.state == STANDING)),
            )
            for trader, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-row.held_back.cents, row.trader))
        return tuple(rows)

    @property
    def by_reason(self) -> tuple[ReasonLine, ...]:
        """The decisions folded by the ground they were granted on, most costly first.

        The reason is free text, so it goes through the write-off fold: case and repeated
        whitespace collapsed, the words kept. ``held_back`` counts only the decisions still
        standing, because a lapsed waiver costs nothing this month and adding it in would
        make the largest row in the report the one that no longer matters.
        """
        grouped: dict[str, list[WaiverLine]] = {}
        labels: dict[str, str] = {}
        for line in self.lines:
            key = reason_of(line.reason)
            labels.setdefault(key, " ".join((line.reason or "").split()) or key)
            grouped.setdefault(key, []).append(line)
        rows = [
            ReasonLine(
                reason=labels[key],
                count=len(members),
                standing=sum(1 for member in members if member.state == STANDING),
                held_back=Money(
                    sum(member.held_back.cents for member in members if member.state == STANDING)
                ),
            )
            for key, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-row.held_back.cents, -row.count, row.reason))
        return tuple(rows)

    @property
    def by_authority(self) -> tuple[AuthorityLine, ...]:
        """The decisions folded by who granted them, most costly first.

        An auditor asks who can give interest away before asking why: a single actor granting
        most of it is a control question, not a customer question.
        """
        grouped: dict[str, list[WaiverLine]] = {}
        for line in self.lines:
            grouped.setdefault(line.waived_by, []).append(line)
        rows = [
            AuthorityLine(
                waived_by=actor,
                count=len(members),
                standing=sum(1 for member in members if member.state == STANDING),
                held_back=Money(
                    sum(member.held_back.cents for member in members if member.state == STANDING)
                ),
            )
            for actor, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-row.held_back.cents, -row.count, row.waived_by))
        return tuple(rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "count": len(self.lines),
            "standing": self.standing,
            "expired": self.expired,
            "revoked": self.revoked,
            "held_back": self.held_back.format(symbol="$"),
            "rows": [line.to_dict() for line in self.lines],
            "traders": [row.to_dict() for row in self.by_trader],
            "reasons": [row.to_dict() for row in self.by_reason],
            "authorities": [row.to_dict() for row in self.by_authority],
            "months": [row.to_dict() for row in self.months],
        }


def state_of(waiver: InterestWaiver, today: date) -> str:
    """Where the decision stands on a given day."""
    if waiver.revoked_at is not None:
        return REVOKED
    if waiver.expires_on is not None and waiver.expires_on < today:
        return EXPIRED
    return STANDING


def build(repos: Repos, *, trader_id: str | None = None) -> WaiverReport:
    """Every waiver ever recorded, newest first, with what it holds back.

    ``held_back`` is computed with the waiver ignored, because the whole point of the column
    is the money the decision costs: a report that asked the ledger what is owed would answer
    zero for every row and say nothing.
    """
    now = repos.session.clock.now()
    today = day_of(now, repos.session.timezone)
    lines: list[WaiverLine] = []
    for waiver in repos.waivers.all_waivers():
        declaration = repos.declarations.get(waiver.declaration_id)
        if trader_id is not None and declaration.trader_id != trader_id:
            continue
        assessment = repos.assessments.get(waiver.assessment_id)
        due_on = day_of(declaration.lodged_at or declaration.created_at, repos.session.timezone)
        lines.append(
            WaiverLine(
                declaration=declaration.number,
                trader=repos.traders.get(declaration.trader_id).code,
                reason=waiver.reason,
                waived_by=waiver.waived_by,
                waived_at=waiver.waived_at,
                expires_on=waiver.expires_on,
                state=state_of(waiver, today),
                held_back=interest_for(repos, assessment, due_on=due_on, as_of=today, respect_waiver=False),
            )
        )
    lines.sort(key=lambda line: (line.waived_at, line.declaration), reverse=True)
    ordered = tuple(lines)
    return WaiverReport(lines=ordered, as_of=now, months=by_month(ordered))


def month_key(instant: datetime) -> str:
    """The ``YYYY-MM`` a decision belongs to."""
    return f"{instant.year:04d}-{instant.month:02d}"


def by_month(lines: tuple[WaiverLine, ...] | list[WaiverLine]) -> tuple[MonthWaivers, ...]:
    """Fold the decisions by the month they were made in, oldest first.

    Goodwill is a budget nobody writes down: the report shows what is being held back today, and
    the month view shows whether that is growing. Only standing decisions count towards the money,
    exactly as the totals above do, so a month of waivers that have all lapsed does not read as an
    expensive month.
    """
    buckets: dict[str, list[WaiverLine]] = {}
    for line in lines:
        buckets.setdefault(month_key(line.waived_at), []).append(line)
    rows = [
        MonthWaivers(
            month=month,
            count=len(members),
            standing=sum(1 for member in members if member.state == STANDING),
            held_back=Money(sum(member.held_back.cents for member in members if member.state == STANDING)),
        )
        for month, members in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: row.month))


__all__ = [
    "AuthorityLine",
    "MonthWaivers",
    "ReasonLine",
    "TraderWaivers",
    "WaiverLine",
    "WaiverReport",
    "build",
    "by_month",
    "month_key",
    "state_of",
]
