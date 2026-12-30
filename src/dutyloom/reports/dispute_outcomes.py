"""How the arguments ended, and how long each one took to end.

``report disputes`` shows what is still open, which is the money nobody can act on. It says
nothing about the arguments already settled, and that is where the pattern lives: a client
who disputes every assessment and withdraws every one of them is doing something different
from a client whose disputes are upheld, and a resolution that took ninety days cost the
broker ninety days of frozen interest whether it was won or lost.

So this report closes the loop. Each settled dispute is folded by how it ended - resolved in
the client's favour or withdrawn - and by the words the person used, the same fold the
write-off reasons use. The age is reported per outcome rather than averaged across all of
them, because a fast withdrawal and a slow upheld case are different facts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, elapsed_days, format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.write_offs import UNSTATED, reason_of
from dutyloom.spec.disputes import Dispute


@dataclass(frozen=True)
class OutcomeLine:
    """One way an argument ended, and what it cost to get there."""

    state: str
    resolution: str
    count: int
    days_total: int
    oldest_days: int
    at_stake: Money

    @property
    def mean_days(self) -> int:
        """How long this kind of argument usually takes, rounded down."""
        if not self.count:
            return 0
        return self.days_total // self.count

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "resolution": self.resolution,
            "count": self.count,
            "mean_days": self.mean_days,
            "oldest_days": self.oldest_days,
            "at_stake": self.at_stake.format(symbol="$"),
        }


@dataclass(frozen=True)
class DisputeOutcomesReport:
    """Every settled dispute in the window, folded by how it ended."""

    since: datetime | None
    until: datetime | None
    rows: tuple[OutcomeLine, ...]

    @property
    def settled_count(self) -> int:
        return sum(row.count for row in self.rows)

    @property
    def at_stake(self) -> Money:
        return Money(sum(row.at_stake.cents for row in self.rows))

    @property
    def withdrawn_count(self) -> int:
        return sum(row.count for row in self.rows if row.state == "withdrawn")

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": format_instant(self.since) if self.since else None,
            "until": format_instant(self.until) if self.until else None,
            "settled_count": self.settled_count,
            "withdrawn_count": self.withdrawn_count,
            "at_stake": self.at_stake.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def _days(dispute: Dispute, tz: tzinfo) -> int:
    """Whole desk days between opening and settling, never negative.

    The rule itself lives in `clock.elapsed_days`, so a dispute and a declaration wait are
    measured the same way.
    """
    if dispute.resolved_at is None:
        return 0
    return elapsed_days(dispute.opened_at, dispute.resolved_at, tz)


def fold(settled: list[tuple[Dispute, Money]], tz: tzinfo = UTC) -> tuple[OutcomeLine, ...]:
    """Group settled disputes by state and by the words used to close them.

    The resolution is free text, so it goes through the write-off fold: case and runs of
    whitespace collapsed, the words kept. A dispute closed with no words at all is its own
    row rather than a dropped one, because "closed, no reason given" is a fact about the
    process.
    """
    buckets: dict[tuple[str, str], list[tuple[Dispute, Money]]] = {}
    labels: dict[tuple[str, str], str] = {}
    for dispute, amount in settled:
        key = (dispute.state.value, reason_of(dispute.resolution))
        labels.setdefault(key, " ".join((dispute.resolution or "").split()) or UNSTATED)
        buckets.setdefault(key, []).append((dispute, amount))

    rows: list[OutcomeLine] = []
    for key, items in buckets.items():
        days = [_days(dispute, tz) for dispute, _ in items]
        rows.append(
            OutcomeLine(
                state=key[0],
                resolution=labels[key],
                count=len(items),
                days_total=sum(days),
                oldest_days=max(days),
                at_stake=Money(sum(amount.cents for _, amount in items)),
            )
        )
    return tuple(sorted(rows, key=lambda row: (-row.count, -row.at_stake.cents, row.resolution)))


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> DisputeOutcomesReport:
    """Settled disputes in the window, folded by outcome."""
    settled = repos.disputes.settled(since=since, until=until)
    pairs = [(dispute, repos.assessments.get(dispute.assessment_id).total) for dispute in settled]
    return DisputeOutcomesReport(since=since, until=until, rows=fold(pairs, repos.session.timezone))


__all__ = ["DisputeOutcomesReport", "OutcomeLine", "build", "fold"]
