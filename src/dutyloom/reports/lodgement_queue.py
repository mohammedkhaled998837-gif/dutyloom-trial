"""The desk's morning list: what can be lodged today, and what is holding the rest.

A broker starts the day with a book of drafts and one question - which of these can go in now -
and the readiness check answers it one declaration at a time. Read as a list, the same checks
give the order to work in: everything that is ready, oldest arrival first, because the lodgement
window runs from the day the goods landed, and behind it the drafts that are waiting on
something, each with the reasons it cannot go yet.

Nothing here is a second copy of the rules. Every row is the readiness answer the lodgement
itself would give, so the queue cannot say a declaration is ready and then have the desk refuse
it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.declaration_guards import DeclarationGuards
from dutyloom.spec.common import text_of
from dutyloom.spec.declarations import EDITABLE_STATES
from dutyloom.store.declarations_repo import DeclarationFilter

OPEN_STATES = EDITABLE_STATES


@dataclass(frozen=True)
class QueueRow:
    """One declaration in the queue, with what lodgement would say about it."""

    declaration: str
    state: str
    trader: str
    shipment: str
    arrived_on: str
    days_since_arrival: int
    ready: bool
    waiting_on: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "state": self.state,
            "trader": self.trader,
            "shipment": self.shipment,
            "arrived_on": self.arrived_on,
            "days_since_arrival": self.days_since_arrival,
            "ready": self.ready,
            "waiting_on": list(self.waiting_on),
        }


@dataclass(frozen=True)
class LodgementQueue:
    """The ready rows and the blocked ones, each in the order they should be worked."""

    ready: tuple[QueueRow, ...]
    blocked: tuple[QueueRow, ...]

    @property
    def total(self) -> int:
        return len(self.ready) + len(self.blocked)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declarations": self.total,
            "ready": len(self.ready),
            "blocked": len(self.blocked),
            "ready_rows": [row.to_dict() for row in self.ready],
            "blocked_rows": [row.to_dict() for row in self.blocked],
            "rows": [row.to_dict() for row in self.ready + self.blocked],
        }


class _Readiness(DeclarationGuards):
    """A readiness reader, so the queue asks the same rules lodgement does."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos
        self.as_of = repos.today()


def build(repos: Repos, *, limit: int | None = None) -> LodgementQueue:
    """Read every open declaration's readiness and split the book into ready and blocked."""
    reader = _Readiness(repos)
    today = repos.today()
    ready: list[QueueRow] = []
    blocked: list[QueueRow] = []
    for state in OPEN_STATES:
        for declaration in repos.declarations.all(DeclarationFilter(state=state, limit=limit)):
            shipment = repos.shipments.get(declaration.shipment_id)
            answer = reader.readiness(declaration.id)
            rows = cast(list[dict[str, object]], answer["checks"])
            failing = tuple(text_of(row, "check") for row in rows if not row["ok"])
            row = QueueRow(
                declaration=declaration.number,
                state=declaration.state.value,
                trader=repos.traders.get(declaration.trader_id).code,
                shipment=shipment.reference,
                arrived_on=day_of(shipment.arrival_at, repos.session.timezone).isoformat(),
                days_since_arrival=(today - day_of(shipment.arrival_at, repos.session.timezone)).days,
                ready=bool(answer["ready"]),
                waiting_on=failing,
            )
            (ready if row.ready else blocked).append(row)
    ready.sort(key=lambda row: (-row.days_since_arrival, row.declaration))
    blocked.sort(key=lambda row: (-row.days_since_arrival, row.declaration))
    return LodgementQueue(ready=tuple(ready), blocked=tuple(blocked))
