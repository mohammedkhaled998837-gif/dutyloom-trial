"""How long a declaration spends in the broker's hands, and in the authority's.

Two waits matter and they have different owners. From the draft to the lodgement is the broker's
own speed: the documents, the classification, the client's invoice. From the lodgement to the
release is the authority's, and a broker cannot shorten it but can warn a client about it. Adding
them gives the time a consignment takes from the first line to the gate.

A declaration still open is not a missing row. It is counted in the stage it is sitting in, with
its age so far, because a file that has waited three weeks for documents is exactly what this
report exists to show. Only the stages a declaration has actually reached are measured, so the
medians are over real elapsed time and not over zeros.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.spec.declarations import Declaration
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["CycleTime", "Stage", "build"]


def _days(start: datetime, end: datetime, tz: tzinfo = UTC) -> int:
    """Whole desk days between two instants, never negative."""
    return elapsed_days(start, end, tz)


@dataclass
class Stage:
    """One wait: how many declarations reached it, and how long they took."""

    name: str
    measured: list[int] = field(default_factory=list)
    open_now: int = 0

    def add(self, days: int, *, finished: bool) -> None:
        self.measured.append(days)
        if not finished:
            self.open_now += 1

    @property
    def count(self) -> int:
        return len(self.measured)

    @property
    def median(self) -> float:
        if not self.measured:
            return 0.0
        ordered = sorted(self.measured)
        middle = len(ordered) // 2
        if len(ordered) % 2:
            return float(ordered[middle])
        return round((ordered[middle - 1] + ordered[middle]) / 2, 1)

    @property
    def mean(self) -> float:
        if not self.measured:
            return 0.0
        return round(sum(self.measured) / len(self.measured), 1)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.name,
            "count": self.count,
            "median_days": self.median,
            "mean_days": self.mean,
            "worst_days": max(self.measured) if self.measured else 0,
            "open_now": self.open_now,
        }


@dataclass
class TraderCycle:
    """One trader's waits, so a slow client can be told apart from a slow month."""

    trader: str
    draft_to_lodged: Stage
    lodged_to_released: Stage

    @property
    def files(self) -> int:
        return max(self.draft_to_lodged.count, self.lodged_to_released.count)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "files": self.files,
            "draft_median_days": self.draft_to_lodged.median,
            "release_median_days": self.lodged_to_released.median,
            "worst_draft_days": max(self.draft_to_lodged.measured or [0]),
        }


@dataclass
class CycleTime:
    """The broker's stage, the authority's stage, and the slowest files."""

    draft_to_lodged: Stage
    lodged_to_released: Stage
    end_to_end: Stage
    slowest: list[dict[str, Any]] = field(default_factory=list)
    traders: list[TraderCycle] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft_to_lodged": self.draft_to_lodged.to_dict(),
            "lodged_to_released": self.lodged_to_released.to_dict(),
            "end_to_end": self.end_to_end.to_dict(),
            "slowest": self.slowest,
            "traders": [row.to_dict() for row in self.traders],
        }


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    trader_id: str | None = None,
    limit: int | None = None,
    slowest: int = 10,
) -> CycleTime:
    """Measure the stages over the declarations created in the window.

    The averages are taken over every declaration in the window: a stage timed on a page of a
    thousand files is a stage timed on whichever thousand the ordering happened to reach, and
    ``slowest`` is the only thing here that is a list rather than a measurement.
    """
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit))
    now = repos.session.clock.now()
    report = CycleTime(
        draft_to_lodged=Stage(name="draft_to_lodged"),
        lodged_to_released=Stage(name="lodged_to_released"),
        end_to_end=Stage(name="end_to_end"),
    )
    rows: list[dict[str, Any]] = []
    per_trader: dict[str, TraderCycle] = {}
    for declaration in declarations:
        if declaration.void_reason is not None:
            continue
        if since is not None and declaration.created_at < since:
            continue
        if until is not None and declaration.created_at > until:
            continue
        _measure(report, declaration, now=now)
        code = repos.traders.get(declaration.trader_id).code
        cycle = per_trader.get(code)
        if cycle is None:
            cycle = TraderCycle(
                trader=code,
                draft_to_lodged=Stage(name="draft_to_lodged"),
                lodged_to_released=Stage(name="lodged_to_released"),
            )
            per_trader[code] = cycle
        _measure(
            CycleTime(
                draft_to_lodged=cycle.draft_to_lodged,
                lodged_to_released=cycle.lodged_to_released,
                end_to_end=Stage(name="end_to_end"),
            ),
            declaration,
            now=now,
        )
        if declaration.lodged_at is not None:
            rows.append(
                {
                    "declaration": declaration.number,
                    "trader": repos.traders.get(declaration.trader_id).code,
                    "state": declaration.state.value,
                    "waiting_days": _days(declaration.created_at, declaration.released_at or now),
                }
            )
    rows.sort(key=lambda row: int(row["waiting_days"]), reverse=True)
    report.slowest = rows[:slowest]
    # Slowest first: the trader whose files sit longest is the conversation to have.
    report.traders = sorted(
        per_trader.values(),
        key=lambda row: (-row.draft_to_lodged.median, row.trader),
    )
    return report


def _measure(report: CycleTime, declaration: Declaration, *, now: datetime) -> None:
    """Add one declaration to every stage it has reached."""
    if declaration.lodged_at is not None:
        report.draft_to_lodged.add(
            _days(declaration.created_at, declaration.lodged_at),
            finished=True,
        )
    else:
        report.draft_to_lodged.add(_days(declaration.created_at, now), finished=False)
    if declaration.lodged_at is not None:
        if declaration.released_at is not None:
            report.lodged_to_released.add(
                _days(declaration.lodged_at, declaration.released_at), finished=True
            )
            report.end_to_end.add(_days(declaration.created_at, declaration.released_at), finished=True)
            return
        report.lodged_to_released.add(_days(declaration.lodged_at, now), finished=False)
    report.end_to_end.add(_days(declaration.created_at, now), finished=False)
