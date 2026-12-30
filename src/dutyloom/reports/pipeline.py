"""What is still open, how much money is parked in each stage, and what is stuck.

A broker's day is decided by the pipeline, not the totals: forty drafts nobody lodged are
not the same business as forty declarations sitting assessed and unpaid, and a single
declaration that has not moved for three weeks is usually the one that turns into a
complaint. This report reads every open declaration once and groups it by the stage it is
waiting in, with the age of the oldest file in each stage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

OPEN_STATES: tuple[DeclarationState, ...] = (
    DeclarationState.DRAFT,
    DeclarationState.LODGED,
    DeclarationState.ASSESSED,
    DeclarationState.PAID,
    DeclarationState.ON_HOLD,
    DeclarationState.AMENDED,
)

STUCK_DAYS = 14


@dataclass(frozen=True)
class Stage:
    """One state, the declarations waiting in it, and the money they hold."""

    state: str
    count: int
    oldest_days: int
    outstanding: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "count": self.count,
            "oldest_days": self.oldest_days,
            "outstanding": self.outstanding.format(symbol="$"),
        }


@dataclass(frozen=True)
class StuckLine:
    """An open declaration that has not moved for a while."""

    declaration: str
    trader: str
    state: str
    idle_days: int
    outstanding: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "state": self.state,
            "idle_days": self.idle_days,
            "outstanding": self.outstanding.format(symbol="$"),
        }


@dataclass(frozen=True)
class TraderPipeline:
    """One trader's open files, and how long the oldest has waited."""

    trader: str
    open_count: int
    stuck: int
    oldest_days: int
    outstanding: Money
    oldest_declaration: str | None = None
    by_stage: tuple[tuple[str, int], ...] = ()
    money_by_stage: tuple[tuple[str, Money], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "open_count": self.open_count,
            "stuck": self.stuck,
            "oldest_days": self.oldest_days,
            "outstanding": self.outstanding.format(symbol="$"),
            "oldest_declaration": self.oldest_declaration,
            "by_stage": dict(self.by_stage),
            "money_by_stage": {state: amount.format(symbol="$") for state, amount in self.money_by_stage},
        }


@dataclass(frozen=True)
class PipelineReport:
    """The stages in lifecycle order, plus the files that have stopped moving."""

    stages: tuple[Stage, ...]
    stuck: tuple[StuckLine, ...]
    as_of: datetime
    traders: tuple[TraderPipeline, ...] = ()

    @property
    def open_count(self) -> int:
        return sum(stage.count for stage in self.stages)

    @property
    def outstanding(self) -> Money:
        return Money(sum(stage.outstanding.cents for stage in self.stages))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "open_count": self.open_count,
            "outstanding": self.outstanding.format(symbol="$"),
            "stages": [stage.to_dict() for stage in self.stages],
            "stuck": [line.to_dict() for line in self.stuck],
            "traders": [row.to_dict() for row in self.traders],
        }


def idle_days(declaration: Declaration, now: datetime, tz: tzinfo = UTC) -> int:
    """Days since the declaration last changed state, never negative."""
    return elapsed_days(declaration.updated_at, now, tz)


def build(repos: Repos, *, trader_id: str | None = None, stuck_days: int = STUCK_DAYS) -> PipelineReport:
    """Group every open declaration by stage and list the ones that stopped moving.

    A voided or released declaration is finished business and stays out. A held
    declaration is reported in the hold stage whatever it would resume into, because the
    stage a file is *in* is the one that decides who has to act next.
    """
    now = repos.session.clock.now()
    tz = repos.session.timezone
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=None))
    by_state: dict[DeclarationState, list[Declaration]] = {}
    stuck: list[StuckLine] = []
    for declaration in declarations:
        if declaration.state not in OPEN_STATES:
            continue
        by_state.setdefault(declaration.state, []).append(declaration)
        age = idle_days(declaration, now, tz)
        if age >= stuck_days:
            trader = repos.traders.get(declaration.trader_id)
            stuck.append(
                StuckLine(
                    declaration=declaration.number,
                    trader=trader.code,
                    state=declaration.state.value,
                    idle_days=age,
                    outstanding=outstanding_for(repos, declaration),
                )
            )
    stages: list[Stage] = []
    for state in OPEN_STATES:
        members = by_state.get(state, [])
        running = Money.zero()
        for declaration in members:
            running = running + outstanding_for(repos, declaration)
        stages.append(
            Stage(
                state=state.value,
                count=len(members),
                oldest_days=max((idle_days(declaration, now, tz) for declaration in members), default=0),
                outstanding=running,
            )
        )
    stuck.sort(key=lambda line: (-line.idle_days, line.declaration))
    return PipelineReport(
        stages=tuple(stages),
        stuck=tuple(stuck),
        as_of=now,
        traders=traders_of(repos, by_state, now, stuck_days),
    )


def oldest_of(members: list[Declaration], now: datetime, tz: tzinfo = UTC) -> str | None:
    """The declaration that has waited longest, so the row names the file to open first.

    A count says there is a queue and a day count says how bad it is; the number is what gets
    somebody to open the file. Ties go to the lower declaration number so the same data always
    names the same file.
    """
    if not members:
        return None
    return min(members, key=lambda member: (-idle_days(member, now, tz), member.number)).number


def stage_counts(members: list[Declaration]) -> tuple[tuple[str, int], ...]:
    """How many of this trader's open files sit in each stage, in lifecycle order.

    A trader with four files all in draft needs a different call from one with four spread
    across paid and held, and the total alone cannot tell the two apart. Stages with nothing in
    them are left out rather than listed as zeroes.
    """
    counts: dict[str, int] = {}
    for member in members:
        counts[member.state.value] = counts.get(member.state.value, 0) + 1
    return tuple((state.value, counts[state.value]) for state in OPEN_STATES if state.value in counts)


def money_by_stage(repos: Repos, members: list[Declaration]) -> tuple[tuple[str, Money], ...]:
    """What the trader's duty is worth in each stage, in lifecycle order.

    The count says how many files are waiting and the money says what the wait is worth: ten
    drafts with nothing assessed hold no duty at all, while one assessed file that nobody has
    released holds all of it. Stages with nothing in them are left out.
    """
    totals: dict[str, int] = {}
    for member in members:
        cents = outstanding_for(repos, member).cents
        if cents:
            totals[member.state.value] = totals.get(member.state.value, 0) + cents
    return tuple((state.value, Money(totals[state.value])) for state in OPEN_STATES if state.value in totals)


def traders_of(
    repos: Repos,
    by_state: dict[DeclarationState, list[Declaration]],
    now: datetime,
    stuck_days: int,
) -> tuple[TraderPipeline, ...]:
    """Fold the open files per trader, the one with the most parked money first.

    The stage view says where the queue is and the stuck list says which file stopped; this
    says whose queue it is, which is the answer when a client calls to ask where their goods
    are. Sorted by the money parked rather than the count, because the file that matters is the
    one holding the most duty, not the one that happens to be the third of three.
    """
    tz = repos.session.timezone
    buckets: dict[str, list[Declaration]] = {}
    for members in by_state.values():
        for declaration in members:
            buckets.setdefault(declaration.trader_id, []).append(declaration)
    rows = [
        TraderPipeline(
            trader=repos.traders.get(trader_id).code,
            open_count=len(members),
            stuck=sum(1 for member in members if idle_days(member, now, tz) >= stuck_days),
            oldest_days=max((idle_days(member, now, tz) for member in members), default=0),
            outstanding=Money(sum(outstanding_for(repos, member).cents for member in members)),
            oldest_declaration=oldest_of(members, now, tz),
            by_stage=stage_counts(members),
            money_by_stage=money_by_stage(repos, members),
        )
        for trader_id, members in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.outstanding.cents, -row.stuck, row.trader)))


def outstanding_for(repos: Repos, declaration: Declaration) -> Money:
    """The duty still owed on a declaration, read from its current assessment."""
    assessment = repos.assessments.current_for_declaration(declaration.id)
    if assessment is None:
        return Money.zero()
    return Money(repos.assessments.remaining_cents(assessment.id))


__all__ = [
    "OPEN_STATES",
    "STUCK_DAYS",
    "PipelineReport",
    "Stage",
    "StuckLine",
    "TraderPipeline",
    "build",
    "idle_days",
    "money_by_stage",
    "oldest_of",
    "outstanding_for",
    "stage_counts",
    "traders_of",
]
