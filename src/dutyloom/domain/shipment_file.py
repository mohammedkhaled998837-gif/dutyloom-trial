"""The whole file for one consignment, in one answer.

A carrier, an authority or a colleague asking about a shipment wants the file, not a list of
commands: what the consignment is, which declarations are on it and where each stands, what
papers are filed and what is still missing, what is deferred under a bond, and what is between
it and release.

Every number here is read from the record that owns it - the assessment for the charge, the
ledger for the balance, the document register for the papers, the bond deferrals for the room -
so the file cannot disagree with the commands a reader would otherwise run one at a time.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.declaration_guards import DeclarationGuards
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

__all__ = ["ShipmentFile", "ShipmentFileService"]


@dataclass(frozen=True)
class FileDeclaration:
    """One declaration on the consignment, with its charge, papers and bond room."""

    declaration: str
    state: str
    total: Money
    outstanding: Money
    documents: int
    missing_documents: tuple[str, ...]
    deferred: Money
    held: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "state": self.state,
            "total": self.total.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "documents": self.documents,
            "missing_documents": list(self.missing_documents),
            "deferred": self.deferred.format(symbol="$"),
            "held": self.held,
        }


@dataclass(frozen=True)
class ShipmentFile:
    """A consignment and everything filed against it."""

    shipment: str
    trader: str
    status: str
    mode: str
    port: str
    arrived_on: str
    declarations: tuple[FileDeclaration, ...]

    @property
    def charge(self) -> Money:
        return Money(sum(row.total.cents for row in self.declarations))

    @property
    def outstanding(self) -> Money:
        return Money(sum(row.outstanding.cents for row in self.declarations))

    @property
    def missing(self) -> int:
        return sum(len(row.missing_documents) for row in self.declarations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "trader": self.trader,
            "status": self.status,
            "mode": self.mode,
            "port": self.port,
            "arrived_on": self.arrived_on,
            "declarations": len(self.declarations),
            "charge": self.charge.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "missing_documents": self.missing,
            "rows": [row.to_dict() for row in self.declarations],
        }


class _DocumentRules(DeclarationGuards):
    """The document rules, so the file asks the same question lodgement does."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos
        self.as_of = repos.today()

    def missing_for(self, declaration: Declaration) -> tuple[str, ...]:
        lines = self.repos.declarations.lines(declaration.id)
        return tuple(self._missing_documents(declaration, lines))


class ShipmentFileService:
    """Builds one consignment's file from the records that own each part of it."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def file_for(self, reference: str) -> ShipmentFile:
        """Everything filed against one consignment, in one answer."""
        shipment = self.repos.shipments.require_by_reference(reference)
        trader = self.repos.traders.get(shipment.trader_id)
        rules = _DocumentRules(self.repos)
        rows: list[FileDeclaration] = []
        for declaration in self.repos.declarations.all(
            DeclarationFilter(shipment_id=shipment.id, limit=None)
        ):
            assessment = self.repos.assessments.current_for_declaration(declaration.id)
            documents = self.repos.documents.for_declaration(declaration.id)
            deferred = self.repos.billing.open_deferrals(declaration.id)
            rows.append(
                FileDeclaration(
                    declaration=declaration.number,
                    state=declaration.state.value,
                    total=Money.zero() if assessment is None else assessment.total,
                    outstanding=Money.zero()
                    if assessment is None
                    else Money(self.repos.assessments.remaining_cents(assessment.id)),
                    documents=len(documents),
                    missing_documents=rules.missing_for(declaration)
                    if declaration.state is not DeclarationState.RELEASED
                    else (),
                    deferred=deferred,
                    held=declaration.is_held,
                )
            )
        rows.sort(key=lambda row: row.declaration)
        return ShipmentFile(
            shipment=shipment.reference,
            trader=trader.code,
            status=shipment.status.value,
            mode=shipment.mode.value,
            port=shipment.port_code,
            arrived_on=day_of(shipment.arrival_at, self.repos.session.timezone).isoformat(),
            declarations=tuple(rows),
        )
