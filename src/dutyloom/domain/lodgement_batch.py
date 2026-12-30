"""Lodging a consignment's declarations in one pass.

The desk does not lodge one declaration at a time when a vessel lands: it takes the shipment,
works down its drafts, and lodges every one that is ready. Doing that by hand means remembering
which of them the readiness check refused and why, and a declaration left behind is a shipment
that cannot close.

A batch therefore lodges what it can and names what it could not, with the checks that refused
it - the same readiness answer the single lodgement gives. Nothing is lodged on a guess: a
declaration whose readiness is not clean is left exactly as it was, and the batch says so.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, cast

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.lodgement_preview import LodgementPreview
from dutyloom.errors import DutyloomError
from dutyloom.spec.declarations import EDITABLE_STATES, Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter

OPEN_STATES = EDITABLE_STATES
RELEASABLE_STATES: tuple[DeclarationState, ...] = (
    DeclarationState.LODGED,
    DeclarationState.ASSESSED,
    DeclarationState.ON_HOLD,
    DeclarationState.PAID,
)


@dataclass(frozen=True)
class LodgedInBatch:
    """One declaration the batch lodged."""

    declaration: str
    total: str
    notices: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"declaration": self.declaration, "total": self.total, "notices": list(self.notices)}


@dataclass(frozen=True)
class LeftBehind:
    """One declaration the batch refused, and the checks that refused it."""

    declaration: str
    waiting_on: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"declaration": self.declaration, "waiting_on": list(self.waiting_on)}


@dataclass
class BatchResult:
    """What a lodgement batch did, and what it left for the desk."""

    dry_run: bool
    lodged: list[LodgedInBatch] = field(default_factory=list)
    left: list[LeftBehind] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.left

    def to_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "lodged": len(self.lodged),
            "left_behind": len(self.left),
            "lodged_rows": [row.to_dict() for row in self.lodged],
            "left_rows": [row.to_dict() for row in self.left],
            "rows": [row.to_dict() for row in self.lodged] + [row.to_dict() for row in self.left],
        }


def _declarations_in(
    repos: Repos, shipment_id: str, states: tuple[DeclarationState, ...], limit: int | None
) -> list[Declaration]:
    rows: list[Declaration] = []
    for state in states:
        rows.extend(
            repos.declarations.all(DeclarationFilter(shipment_id=shipment_id, state=state, limit=limit))
        )
    rows.sort(key=lambda declaration: declaration.number)
    return rows


def lodge_shipment(
    repos: Repos, shipment_id: str, *, dry_run: bool = False, limit: int | None = None
) -> BatchResult:
    """Lodge every ready declaration on one shipment, naming the ones left behind."""
    service = DeclarationService(repos)
    result = BatchResult(dry_run=dry_run)
    for declaration in _declarations_in(repos, shipment_id, OPEN_STATES, limit):
        answer = service.readiness(declaration.id)
        checks = cast(list[dict[str, object]], answer["checks"])
        failing = tuple(str(check["check"]) for check in checks if not check["ok"])
        if failing or not answer["ready"]:
            result.left.append(LeftBehind(declaration=declaration.number, waiting_on=failing))
            continue
        if dry_run:
            # The preview is the same reading the lodge itself makes, so a batch plan shows the
            # charge and the notices the real run would raise rather than an empty row.
            preview = LodgementPreview(repos).preview(declaration.id).to_dict()
            charge = preview.get("charge", {})
            totals = charge.get("totals", {}) if isinstance(charge, dict) else {}
            result.lodged.append(
                LodgedInBatch(
                    declaration=declaration.number,
                    total=str(totals.get("total", "")) if isinstance(totals, dict) else "",
                    notices=tuple(str(notice) for notice in charge.get("notices", ()))
                    if isinstance(charge, dict)
                    else (),
                )
            )
            continue
        try:
            lodged = service.lodge(declaration.id)
        except DutyloomError as exc:
            result.left.append(LeftBehind(declaration=declaration.number, waiting_on=(exc.code.value,)))
            continue
        result.lodged.append(
            LodgedInBatch(
                declaration=lodged.declaration.number,
                total=lodged.build.totals.total.format(symbol="$"),
                notices=tuple(lodged.build.notices),
            )
        )
    return result


@dataclass(frozen=True)
class ReleasedInBatch:
    """One declaration the batch released."""

    declaration: str
    trader: str

    def to_dict(self) -> dict[str, Any]:
        return {"declaration": self.declaration, "trader": self.trader}


@dataclass
class ReleaseBatchResult:
    """What a release batch did, and what it left for the desk."""

    dry_run: bool
    released: list[ReleasedInBatch] = field(default_factory=list)
    left: list[LeftBehind] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.left

    def to_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "released": len(self.released),
            "left_behind": len(self.left),
            "released_rows": [row.to_dict() for row in self.released],
            "left_rows": [row.to_dict() for row in self.left],
            "rows": [row.to_dict() for row in self.released] + [row.to_dict() for row in self.left],
        }


def release_shipment(
    repos: Repos, shipment_id: str, *, dry_run: bool = False, limit: int | None = None
) -> ReleaseBatchResult:
    """Release every paid declaration on one shipment, naming what is still standing.

    A declaration is released when its charge is settled and nothing is holding it, and the desk
    at the port releases them together as the money lands. A declaration that is still short is
    left exactly as it was and named with the reason, so the batch never promises goods that are
    not free to move.
    """
    if dry_run:
        # The plan is the batch, undone: every declaration goes through the same release the run
        # calls, and the savepoint takes the releases back. A plan that walked its own copy of the
        # release rules could name a declaration the release then refused.
        with repos.session.savepoint():
            return _release_each(repos, shipment_id, dry_run=True, limit=limit)
    return _release_each(repos, shipment_id, dry_run=False, limit=limit)


def _release_each(
    repos: Repos, shipment_id: str, *, dry_run: bool, limit: int | None = None
) -> ReleaseBatchResult:
    service = DeclarationService(repos)
    result = ReleaseBatchResult(dry_run=dry_run)
    for declaration in _declarations_in(repos, shipment_id, RELEASABLE_STATES, limit):
        trader = repos.traders.get(declaration.trader_id)
        try:
            released = service.release(declaration.id)
        except DutyloomError as exc:
            result.left.append(
                LeftBehind(
                    declaration=declaration.number,
                    waiting_on=_waiting_on(repos, declaration, exc),
                )
            )
            continue
        result.released.append(ReleasedInBatch(declaration=released.number, trader=trader.code))
    return result


def _waiting_on(repos: Repos, declaration: Declaration, exc: DutyloomError) -> tuple[str, ...]:
    """Why the release refused, in the words the desk uses.

    The refusal itself comes from the release; the reason is read from the declaration the
    release was looking at, because "not paid" and "held" are what the desk can act on and an
    error code is not.
    """
    if declaration.is_held:
        return ("held",)
    assessment = repos.assessments.current_for_declaration(declaration.id)
    if assessment is not None and repos.assessments.remaining_cents(assessment.id) > 0:
        return ("not paid",)
    return (exc.code.value,)
