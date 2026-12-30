"""Every hold for inspection: how long it lasted, why, and who it happened to.

A hold stops the goods and starts a clock the broker does not control. The current holds are a
queue - ``report holds`` answers that - but the question asked at the end of a quarter is
different: how often are this broker's files stopped, for how long, and on what grounds. A trader
whose consignments are inspected every third time is a different conversation from one who has
never been stopped, and neither is visible from the open queue.

Each episode is read from the audit trail, because a declaration can be held more than once and
only the trail keeps the earlier ones: a transition into ``held`` opens an episode, and the
transition out of it closes it. An episode still open is counted with its age so far.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from typing import Any

from dutyloom.clock import UTC, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.spec.common import optional_text_of
from dutyloom.store.audit_repo import AuditFilter
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["Inspection", "Inspections", "build"]


@dataclass
class Inspection:
    """One hold, from the transition that started it to the one that ended it."""

    declaration: str
    trader: str
    reason: str
    held_at: datetime
    released_at: datetime | None
    tz: tzinfo = UTC

    def to_dict(self, *, now: datetime) -> dict[str, Any]:
        end = self.released_at or now
        return {
            "declaration": self.declaration,
            "trader": self.trader,
            "reason": self.reason,
            "held_at": self.held_at.isoformat(),
            "released_at": self.released_at.isoformat() if self.released_at else None,
            "days": elapsed_days(self.held_at, end, self.tz),
            "open": self.released_at is None,
        }


@dataclass
class Inspections:
    """Every episode in the window, with the rates and durations behind them."""

    episodes: list[Inspection] = field(default_factory=list)
    declarations_read: int = 0
    declarations_held: int = 0
    until: datetime | None = None

    def to_dict(self, *, now: datetime, top: int = 20) -> dict[str, Any]:
        if self.until is not None:
            now = min(now, self.until - timedelta(microseconds=1))
        rows = [row.to_dict(now=now) for row in self.episodes]
        durations = sorted(row["days"] for row in rows)
        open_now = sum(1 for row in rows if row["open"])
        by_reason: dict[str, int] = {}
        for row in rows:
            key = optional_text_of(row, "reason") or "no reason recorded"
            by_reason[key] = by_reason.get(key, 0) + 1
        return {
            "declarations_read": self.declarations_read,
            "declarations_held": self.declarations_held,
            "episodes": len(rows),
            "open_now": open_now,
            "median_days": _median(durations),
            "longest_days": durations[-1] if durations else 0,
            "by_reason": [
                {"reason": reason, "episodes": count}
                for reason, count in sorted(by_reason.items(), key=lambda item: -item[1])
            ],
            "rows": sorted(rows, key=lambda row: -row["days"])[:top],
        }


def _median(values: list[int]) -> float:
    if not values:
        return 0.0
    middle = len(values) // 2
    if len(values) % 2:
        return float(values[middle])
    return round((values[middle - 1] + values[middle]) / 2, 1)


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    trader_id: str | None = None,
    limit: int | None = None,
) -> Inspections:
    """Walk the audit trail of each declaration and collect its inspection episodes."""
    report = Inspections(until=until)
    declarations = repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=limit))
    for declaration in declarations:
        if until is not None and declaration.created_at >= until:
            continue
        report.declarations_read += 1
        trader = repos.traders.get(declaration.trader_id).code
        episodes = _episodes(repos, declaration.number, trader, until=until)
        if any(since is None or row.held_at >= since for row in episodes):
            report.declarations_held += 1
        for episode in episodes:
            if since is not None and episode.held_at < since:
                continue
            if until is not None and episode.held_at >= until:
                continue
            report.episodes.append(episode)
    return report


def _episodes(repos: Repos, number: str, trader: str, *, until: datetime | None = None) -> list[Inspection]:
    """The holds recorded against one declaration, oldest first."""
    declaration = repos.declarations.find_by_number(number)
    if declaration is None:
        return []
    events = repos.audit.all(
        AuditFilter(entity="declaration", entity_id=declaration.id, until=until, limit=None)
    )
    episodes: list[Inspection] = []
    open_episode: Inspection | None = None
    # Ties are common in a fast test and in a quiet morning: the id orders two events written
    # in the same second, so a hold is never read as ending before it began.
    for event in sorted(events, key=lambda row: (row.at, row.id)):
        if event.action == "hold" and open_episode is None:
            open_episode = Inspection(
                declaration=number,
                trader=trader,
                reason=str(event.payload.get("reason") or ""),
                held_at=event.at,
                released_at=None,
                tz=repos.session.timezone,
            )
        elif event.action == "hold_cleared" and open_episode is not None:
            open_episode.released_at = event.at
            episodes.append(open_episode)
            open_episode = None
    if open_episode is not None:
        episodes.append(open_episode)
    return episodes
