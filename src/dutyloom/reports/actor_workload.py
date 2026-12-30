"""Who did the work, and what kind of work it was.

The book records the actor on every audited change, and a brokerage with more than one person
needs that turned around: who lodges, who takes the money, who amends, who writes a debt off. It
is the difference between a queue that looks busy and a desk that knows where the load sits - and
it is the first thing asked when somebody is away and the work has to be handed over.

Counts, not scores. The report says how many of each action each actor recorded in the window,
when they were first and last active, and how much money passed through the changes that carry an
amount. It does not judge, because the same number means different things for a lodgement clerk and
a credit controller.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.store.audit_repo import AuditFilter

__all__ = ["Actor", "ActorWorkload", "build"]


@dataclass
class Actor:
    """One actor's activity in the window."""

    name: str
    actions: dict[str, int] = field(default_factory=dict)
    moved_cents: int = 0
    first_at: datetime | None = None
    last_at: datetime | None = None

    @property
    def total(self) -> int:
        return sum(self.actions.values())

    def to_dict(self) -> dict[str, Any]:
        return {
            "actor": self.name,
            "events": self.total,
            "by_action": dict(sorted(self.actions.items(), key=lambda item: -item[1])),
            "moved": Money(self.moved_cents).format(symbol="$"),
            "first_at": self.first_at.isoformat() if self.first_at else None,
            "last_at": self.last_at.isoformat() if self.last_at else None,
        }


@dataclass
class ActorWorkload:
    """Every actor who touched the book in the window, busiest first."""

    actors: list[Actor] = field(default_factory=list)

    @property
    def events(self) -> int:
        return sum(row.total for row in self.actors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "actors": len(self.actors),
            "events": self.events,
            "rows": [row.to_dict() for row in self.actors],
        }


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int | None = None,
) -> ActorWorkload:
    """Count the audited changes per actor in the window."""
    events = repos.audit.all(AuditFilter(since=since, until=until, limit=limit))
    seen: dict[str, Actor] = {}
    for event in events:
        row = seen.get(event.actor)
        if row is None:
            row = Actor(name=event.actor)
            seen[event.actor] = row
        row.actions[event.action] = row.actions.get(event.action, 0) + 1
        amount = event.payload.get("amount_cents")
        if isinstance(amount, int):
            row.moved_cents += amount
        row.first_at = event.at if row.first_at is None else min(row.first_at, event.at)
        row.last_at = event.at if row.last_at is None else max(row.last_at, event.at)
    return ActorWorkload(actors=sorted(seen.values(), key=lambda row: (-row.total, row.name)))
