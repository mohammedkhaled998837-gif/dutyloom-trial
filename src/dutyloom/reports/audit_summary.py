"""Who changed what, and how much of it, month by month.

The audit trail answers "what happened to this record"; a supervisor asks a different
question: which actor touched the most declarations this month, and which entity was written
to more than anybody expected. This report folds the trail into counts by actor, entity and
month, so an unusual pattern shows up as a row rather than as an investigation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Any

from dutyloom.clock import UTC, day_of
from dutyloom.domain.context import Repos
from dutyloom.spec.audit import AuditEvent
from dutyloom.store.audit_repo import AuditFilter


@dataclass(frozen=True)
class ActorRow:
    """One actor's activity."""

    actor: str
    events: int

    def to_dict(self) -> dict[str, Any]:
        return {"actor": self.actor, "events": self.events}


@dataclass(frozen=True)
class EntityRow:
    """One entity type's activity."""

    entity: str
    events: int

    def to_dict(self) -> dict[str, Any]:
        return {"entity": self.entity, "events": self.events}


@dataclass(frozen=True)
class ActionRow:
    """One kind of recorded action, and how often it happened."""

    action: str
    events: int
    entities: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "events": self.events,
            "entities": self.entities,
        }


@dataclass(frozen=True)
class DayRow:
    """One day's activity in the trail."""

    day: date
    events: int
    actors: int
    busiest_action: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "day": self.day.isoformat(),
            "events": self.events,
            "actors": self.actors,
            "busiest_action": self.busiest_action,
        }


@dataclass(frozen=True)
class AuditSummary:
    """The trail folded by actor and by entity, newest activity first."""

    actors: tuple[ActorRow, ...]
    entities: tuple[EntityRow, ...]
    since: datetime | None
    until: datetime | None
    days: tuple[DayRow, ...] = ()
    actions: tuple[ActionRow, ...] = ()

    @property
    def events(self) -> int:
        return sum(row.events for row in self.actors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": self.since.isoformat() if self.since else "",
            "until": self.until.isoformat() if self.until else "",
            "events": self.events,
            "actors": [row.to_dict() for row in self.actors],
            "entities": [row.to_dict() for row in self.entities],
            "days": [row.to_dict() for row in self.days],
            "actions": [row.to_dict() for row in self.actions],
        }


# cap:ok top-N grouping of a trail that is already read in full
def by_action(events: list[AuditEvent], *, limit: int = 20) -> tuple[ActionRow, ...]:
    """Fold the trail by the action recorded, most frequent first.

    The entity says what was touched and the actor says who; the action says what was done, and
    it is the one dimension that catches a pattern no single record shows - a run of reversals,
    a burst of voids, a state nobody ever moves out of. ``entities`` counts how many entity
    types the action was used on, so a generic action like ``transition`` is not mistaken for a
    narrow one.
    """
    buckets: dict[str, list[AuditEvent]] = {}
    for event in events:
        buckets.setdefault(event.action, []).append(event)
    rows = [
        ActionRow(
            action=action,
            events=len(members),
            entities=len({member.entity for member in members}),
        )
        for action, members in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.events, row.action))[: max(1, limit)])


def by_day(events: list[AuditEvent], tz: tzinfo = UTC) -> tuple[DayRow, ...]:
    """Fold the trail into one row per desk day, oldest first.

    The trail is a list of what happened and the actors and entities say who and what; the day
    is the shape. A month where every event lands on one afternoon is a bulk import, not a busy
    month, and the two look identical in a total. ``busiest_action`` names the action that
    dominated the day, ties broken alphabetically so the same data always answers the same way.
    """
    buckets: dict[date, list[AuditEvent]] = {}
    for event in events:
        buckets.setdefault(day_of(event.at, tz), []).append(event)
    rows: list[DayRow] = []
    for day, members in buckets.items():
        actions: dict[str, int] = {}
        for member in members:
            actions[member.action] = actions.get(member.action, 0) + 1
        busiest = sorted(actions.items(), key=lambda item: (-item[1], item[0]))[0][0]
        rows.append(
            DayRow(
                day=day,
                events=len(members),
                actors=len({member.actor for member in members}),
                busiest_action=busiest,
            )
        )
    return tuple(sorted(rows, key=lambda row: row.day))


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 20,
) -> AuditSummary:
    """Count the trail by actor and by entity inside a window.

    The window is passed to the query rather than applied afterwards, so a busy month is not
    read in full to be thrown away: the summary is what makes a long trail readable, and
    reading it twice would defeat that.
    """
    events = repos.audit.all(AuditFilter(since=since, until=until, limit=None))
    actors: dict[str, int] = {}
    entities: dict[str, int] = {}
    for event in events:
        actors[event.actor] = actors.get(event.actor, 0) + 1
        entities[event.entity] = entities.get(event.entity, 0) + 1
    actor_rows = sorted(
        (ActorRow(actor=actor, events=count) for actor, count in actors.items()),
        key=lambda row: (-row.events, row.actor),
    )
    entity_rows = sorted(
        (EntityRow(entity=entity, events=count) for entity, count in entities.items()),
        key=lambda row: (-row.events, row.entity),
    )
    keep = max(1, limit)
    return AuditSummary(
        actors=tuple(actor_rows[:keep]),
        entities=tuple(entity_rows[:keep]),
        days=by_day(events, repos.session.timezone),
        actions=by_action(events, limit=keep),
        since=since,
        until=until,
    )


__all__ = [
    "ActionRow",
    "ActorRow",
    "AuditSummary",
    "DayRow",
    "EntityRow",
    "build",
    "by_action",
    "by_day",
]
