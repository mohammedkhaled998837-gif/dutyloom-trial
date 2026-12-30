"""What has to be collected before a consignment can go.

Release is the moment the goods leave the port, and it happens declaration by declaration: a
declaration can only be released once it is paid. The desk standing at a shipment therefore
needs one answer - which of its declarations can go now, and how much money is between it and
the rest - and the total to collect is the number the trader is rung about.

The balance is the ledger's own, so a plan cannot promise a release the desk would refuse. A
declaration that has not been lodged yet is not in the plan at all: nothing has been charged,
and a draft is a piece of work, not a payment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

LODGED_STATES: tuple[DeclarationState, ...] = (
    DeclarationState.LODGED,
    DeclarationState.ASSESSED,
    DeclarationState.ON_HOLD,
    DeclarationState.PAID,
)


@dataclass(frozen=True)
class ReleaseRow:
    """One declaration on the shipment, and what is between it and release."""

    declaration: str
    state: str
    trader: str
    total: Money
    outstanding: Money
    ready: bool
    held: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "state": self.state,
            "trader": self.trader,
            "total": self.total.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "ready": self.ready,
            "held": self.held,
        }


@dataclass(frozen=True)
class ReleasePlan:
    """The declarations that can go now, the money still owed, and the total to collect."""

    shipment: str
    ready: tuple[ReleaseRow, ...]
    waiting: tuple[ReleaseRow, ...]
    released: int

    @property
    def to_collect(self) -> Money:
        return Money(sum(row.outstanding.cents for row in self.waiting))

    @property
    def cleared(self) -> bool:
        return not self.waiting

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "ready": len(self.ready),
            "waiting": len(self.waiting),
            "released": self.released,
            "to_collect": self.to_collect.format(symbol="$"),
            "cleared": self.cleared,
            "ready_rows": [row.to_dict() for row in self.ready],
            "waiting_rows": [row.to_dict() for row in self.waiting],
            "rows": [row.to_dict() for row in self.ready + self.waiting],
        }


def _row(repos: Repos, declaration: Declaration) -> ReleaseRow:
    trader = repos.traders.get(declaration.trader_id)
    assessment = repos.assessments.current_for_declaration(declaration.id)
    if assessment is None:
        return ReleaseRow(
            declaration=declaration.number,
            state=declaration.state.value,
            trader=trader.code,
            total=Money.zero(),
            outstanding=Money.zero(),
            ready=declaration.state is DeclarationState.PAID,
            held=declaration.is_held,
        )
    outstanding = Money(repos.assessments.remaining_cents(assessment.id))
    return ReleaseRow(
        declaration=declaration.number,
        state=declaration.state.value,
        trader=trader.code,
        total=assessment.total,
        outstanding=outstanding,
        ready=declaration.state is DeclarationState.PAID and outstanding.cents == 0,
        held=declaration.is_held,
    )


def build(repos: Repos, shipment_reference: str) -> ReleasePlan:
    """Read one shipment's lodged declarations and what stands between them and release."""
    shipment = repos.shipments.require_by_reference(shipment_reference.strip())
    ready: list[ReleaseRow] = []
    waiting: list[ReleaseRow] = []
    for state in LODGED_STATES:
        for declaration in repos.declarations.all(
            DeclarationFilter(shipment_id=shipment.id, state=state, limit=None)
        ):
            row = _row(repos, declaration)
            (ready if row.ready else waiting).append(row)
    released = len(
        repos.declarations.all(
            DeclarationFilter(shipment_id=shipment.id, state=DeclarationState.RELEASED, limit=None)
        )
    )
    ready.sort(key=lambda row: row.declaration)
    waiting.sort(key=lambda row: (-row.outstanding.cents, row.declaration))
    return ReleasePlan(
        shipment=shipment.reference, ready=tuple(ready), waiting=tuple(waiting), released=released
    )
