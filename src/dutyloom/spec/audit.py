"""The audit trail.

Every write records who did it, what changed and when. The actor is required and
non-blank; SECURITY.md is explicit that this is attribution, not authentication -
the tool trusts the operating system for identity and records it faithfully.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.errors import DutyloomError
from dutyloom.spec.common import Row, instant_of, optional_text_of, text_of
from dutyloom.spec.enums import AuditAction


def _action_of(row: Row) -> str:
    """The verb as recorded, whether or not this build knows it.

    A reader that refuses an unknown verb makes the whole trail unreadable, so an
    unrecognised action is kept as its own text and a known one is normalised.
    """
    raw = text_of(row, "action")
    try:
        return AuditAction.parse(raw, field="action").value
    except DutyloomError:
        return raw


@dataclass(frozen=True)
class AuditEvent:
    """One recorded change."""

    id: str
    entity: str
    entity_id: str
    action: str
    actor: str
    at: datetime
    payload: dict[str, Any]

    @classmethod
    def from_row(cls, row: Row) -> AuditEvent:
        raw = optional_text_of(row, "payload")
        return cls(
            id=text_of(row, "id"),
            entity=text_of(row, "entity"),
            entity_id=text_of(row, "entity_id"),
            action=_action_of(row),
            actor=text_of(row, "actor"),
            at=instant_of(row, "at"),
            payload=json.loads(raw) if raw else {},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "entity": self.entity,
            "entity_id": self.entity_id,
            "action": self.action,
            "actor": self.actor,
            "at": self.at.isoformat(),
            "payload": self.payload,
        }
