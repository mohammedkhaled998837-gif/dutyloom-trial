"""Reading the audit trail.

Writing happens through :meth:`dutyloom.store.db.Session.record` inside the same
transaction as the change it describes; this module only reads, so an audit view
can never create an event.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from dutyloom.clock import format_instant, parse_instant
from dutyloom.spec.audit import AuditEvent
from dutyloom.store.db import Session
from dutyloom.store.sql import limit_tail

_COLUMNS = "id, entity, entity_id, action, actor, at, payload"


@dataclass(frozen=True)
class AuditFilter:
    """The filters an audit listing accepts."""

    entity: str | None = None
    entity_id: str | None = None
    actor: str | None = None
    action: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    # None means the whole trail: a summary of the trail is a count of it.
    limit: int | None = 100
    offset: int = 0


class AuditRepo:
    """Reads the ``audit_events`` table."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def all(self, spec: AuditFilter) -> list[AuditEvent]:
        clauses: list[str] = []
        params: list[object] = []
        if spec.entity:
            clauses.append("entity = ?")
            params.append(spec.entity)
        if spec.entity_id:
            clauses.append("entity_id = ?")
            params.append(spec.entity_id)
        if spec.actor:
            clauses.append("actor = ?")
            params.append(spec.actor)
        if spec.action:
            clauses.append("action = ?")
            params.append(spec.action)
        if spec.since is not None:
            clauses.append("at >= ?")
            params.append(format_instant(spec.since))
        if spec.until is not None:
            clauses.append("at < ?")
            params.append(format_instant(spec.until))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        tail, tail_params = limit_tail(spec.limit, spec.offset)
        rows = self.session.query(
            f"SELECT {_COLUMNS} FROM audit_events {where} ORDER BY at DESC, id DESC {tail}",
            (*params, *tail_params),
        )
        return [AuditEvent.from_row(row) for row in rows]

    def for_entity(self, entity: str, entity_id: str) -> list[AuditEvent]:
        return self.all(AuditFilter(entity=entity, entity_id=entity_id, limit=None))

    def recoveries(self, since: datetime | None = None, until: datetime | None = None) -> list[AuditEvent]:
        """Use the bank date where recorded, falling back to the original audit instant."""
        result = []
        for event in self.all(AuditFilter(entity="write_off", action="recover", limit=None)):
            stamp = event.payload.get("received_at")
            at = parse_instant(stamp) if stamp else event.at
            if (since is None or since <= at) and (until is None or at < until):
                result.append(replace(event, at=at))
        return result

    def count(self) -> int:
        return self.session.count("SELECT COUNT(*) FROM audit_events")
