"""Bonds and bonded transit.

A bond lets duty be deferred: the duty is charged, the goods move, and the money
comes later. The limit is hard. Drawing more than the bond has room for is
refused, an expired bond defers nothing, and a transit movement that misses its
deadline is reported as expired rather than quietly left open.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.billing import Bond, TransitMovement
from dutyloom.spec.common import int_of
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import BondKind, BondState, DeclarationState, TransitState


@dataclass(frozen=True)
class DeferralResult:
    """The bond after a draw, and how much room is left."""

    bond: Bond
    deferred: Money

    def to_dict(self) -> dict[str, object]:
        return {"bond": self.bond.to_dict(), "deferred": self.deferred.format(symbol="$")}


class BondService:
    """Creates bonds, defers duty against them and manages bonded transit."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def create(
        self,
        *,
        trader_id: str,
        reference: str,
        kind: BondKind,
        limit: Money,
        valid_until: datetime,
    ) -> Bond:
        self.repos.billing.require_limit(limit, Money.zero())
        self.repos.traders.get(trader_id)
        return self.repos.billing.create_bond(trader_id, reference, kind.value, limit, valid_until)

    def sweep_expired_bonds(self) -> list[Bond]:
        """Expire every bond whose validity has passed, and say which ones.

        Nothing in this tool runs on a timer: a bond that lapsed is still 'active' in the
        table until somebody sweeps it, and a bond that reads active is a bond a deferral
        will be refused against at the worst possible moment. The sweep is a command so
        an operator can run it before a busy day and see what it changed.
        """
        now = self.repos.session.clock.now()
        return self.repos.billing.expire_bonds(now)

    def adjust(
        self,
        bond_id: str,
        *,
        limit: Money | None = None,
        valid_until: datetime | None = None,
        reason: str,
    ) -> Bond:
        """Change a bond's limit or expiry, and never below what is already deferred.

        A surety is renegotiated all the time - the broker asks for a bigger limit or the
        underwriter extends the year - and until now the only way to record that was to
        open a second bond and defer against it. Lowering the limit under what is already
        used would leave deferred duty backed by nothing.
        """
        note = require_reason(
            reason,
            message="changing a bond needs a reason: the underwriter will ask for it",
            **{"bond": bond_id},
        )
        if limit is None and valid_until is None:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "give a new limit, a new expiry, or both",
                details={"bond": bond_id},
            )
        bond = self.repos.billing.get_bond(bond_id)
        if limit is not None:
            bond = self.repos.billing.set_limit(bond_id, limit)
        if valid_until is not None:
            bond = self.repos.billing.set_valid_until(bond_id, valid_until)
        self.repos.session.record(
            "bond",
            bond_id,
            "adjust",
            {
                "reason": note,
                "limit_cents": bond.limit.cents,
                "valid_until": bond.valid_until.isoformat(),
            },
        )
        return bond

    def renew(
        self,
        bond_id: str,
        *,
        reference: str,
        valid_until: datetime,
        limit: Money | None = None,
    ) -> Bond:
        """Continue a bond onto a new reference when the surety is renewed.

        A facility is renewed every year or two, and the duty deferred under it does not
        go away on the day the old paper expires. The successor carries the same trader
        and kind, the same outstanding draws, and a limit that still covers what is
        deferred; the old bond closes with nothing outstanding so the pair never reads as
        two facilities holding the same charge.
        """
        bond = self.repos.billing.get_bond(bond_id)
        if bond.renewed_by_id:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this bond has already been renewed",
                details={"bond": bond.reference, "successor": bond.renewed_by_id},
            )
        if self.repos.billing.get_bond_by_reference(reference) is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "a bond with that reference already exists",
                details={"reference": reference},
            )
        if valid_until <= bond.valid_until:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a renewal must outlast the bond it replaces",
                details={
                    "current": bond.valid_until.isoformat(),
                    "requested": valid_until.isoformat(),
                },
            )
        new_limit = limit if limit is not None else bond.limit
        self.repos.billing.require_limit(new_limit, bond.used)
        created = self.repos.billing.create_bond(
            bond.trader_id, reference, bond.kind.value, new_limit, valid_until
        )
        successor = self.repos.billing.carry_renewal(bond.id, created.id)
        self.repos.session.record(
            "bond",
            bond.id,
            "renew",
            {"reference": successor.reference, "valid_until": valid_until.isoformat()},
        )
        self.repos.session.record(
            "bond",
            successor.id,
            "renew",
            {"renews": bond.reference, "carried_cents": bond.used.cents},
        )
        return successor

    def close(self, bond_id: str, *, reason: str) -> Bond:
        """Close a facility the broker is done with, once nothing is riding on it.

        A bond is room the authority has granted and the broker uses until it is settled, and
        a facility that is finished - the trader moved to another surety, the arrangement
        ended - has to stop being offered room to new deferrals. Closing is therefore refused
        while anything is still deferred under it or a bonded movement it backs is still open:
        the guarantee would be gone while the duty it covers is still unpaid.

        A reason is required, because the file has to say why room the authority granted is no
        longer available.
        """
        note = require_reason(
            reason,
            message="closing a bond needs a reason: the file has to say why the room is gone",
            **{"bond": bond_id},
        )
        bond = self.repos.billing.get_bond(bond_id)
        if bond.state is BondState.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this bond is already closed",
                details={"bond": bond.reference},
            )
        deferred = self._deferred_under(bond.id)
        if deferred.cents > 0:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "duty is still deferred under this bond; settle it first",
                details={"bond": bond.reference, "deferred": deferred.format()},
            )
        transits = self.repos.billing.open_transits_for_bond(bond.id)
        if transits:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "a bonded movement under this bond is still open; close it first",
                details={"bond": bond.reference, "open_transits": len(transits)},
            )
        return self.repos.billing.close_bond(bond.id, note)

    def _deferred_under(self, bond_id: str) -> Money:
        """What one bond is still holding, as one aggregate.

        It used to add up the first page of draws, so a bond with more draws than a page read as
        empty: it could be closed, and the closable report, with money still deferred under it.
        """
        return Money(self.repos.billing.deferred_under(bond_id))

    def closable(self, bond_id: str) -> dict[str, object]:
        """Whether a bond can be closed now, and what is stopping it."""
        bond = self.repos.billing.get_bond(bond_id)
        deferred = self._deferred_under(bond.id)
        transits = self.repos.billing.open_transits_for_bond(bond.id)
        reasons: list[str] = []
        if bond.state is BondState.CLOSED:
            reasons.append("the bond is already closed")
        if deferred.cents > 0:
            reasons.append(f"{deferred.format()} is still deferred")
        if transits:
            reasons.append(f"{len(transits)} bonded movement(s) are still open")
        return {
            "bond": bond.reference,
            "state": bond.state.value,
            "deferred": deferred.format(symbol="$"),
            "open_transits": len(transits),
            "closable": not reasons,
            "reasons": reasons,
        }

    def deferrals(self, bond_id: str, *, limit: int | None = None) -> dict[str, object]:
        """One bond with the draws it is still holding, oldest first.

        A bond's used amount is one number, and the question the desk asks when it is near the
        limit is which declarations are holding it. The draws are the answer, oldest first, so
        the oldest deferral is the first one to settle when money comes in.
        """
        bond = self.repos.billing.get_bond(bond_id)
        rows = self.repos.billing.open_deferrals_for(bond.id, limit=limit)
        held = Money(sum(int_of(row, "amount_cents") for row in rows))
        return {
            **bond.to_dict(),
            "held_by_listed": held.format(symbol="$"),
            "draws": [
                {
                    "declaration": row["declaration"],
                    "declaration_state": row["declaration_state"],
                    "trader": row["trader"],
                    "amount": Money(int_of(row, "amount_cents")).format(symbol="$"),
                    "opened_at": row["created_at"],
                }
                for row in rows
            ],
        }

    def transfer(
        self, from_bond_id: str, to_bond_id: str, *, declaration_id: str, amount: Money
    ) -> DeferralResult:
        """Move deferred duty from one bond onto another of the same trader.

        A bond fills up while another facility sits empty, or one is about to expire with the goods
        still moving. The draw is the same duty either way, so it moves rather than being settled
        and drawn again - a settle would mark the declaration paid and lose the deferral - and the
        target has to have the room and still be usable.
        """
        source = self.repos.billing.get_bond(from_bond_id)
        target = self.repos.billing.get_bond(to_bond_id)
        if source.id == target.id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a transfer needs two different bonds",
                details={"bond": source.reference},
            )
        if source.trader_id != target.trader_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a bond only carries its own trader's duty",
                details={"from": source.reference, "to": target.reference},
            )
        now = self.repos.session.clock.now()
        if not target.is_usable_at(now):
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "the bond receiving the transfer is not usable today",
                details={"bond": target.reference, "state": target.state.value},
            )
        self.repos.billing.require_transfer(amount)
        self.repos.billing.transfer_deferral(source.id, target.id, declaration_id, amount)
        return DeferralResult(bond=self.repos.billing.get_bond(target.id), deferred=amount)

    def _require_same_trader(self, bond: Bond, declaration: Declaration) -> None:
        """Refuse a movement where the facility and the goods belong to different traders.

        Deferring duty and moving it both check this, and both wrote the refusal out. A bond
        secures one trader's duty; lending it to another's goods is a different facility.
        """
        if bond.trader_id != declaration.trader_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the bond belongs to a different trader than the declaration",
                details={
                    "bond_trader": bond.trader_id,
                    "declaration_trader": declaration.trader_id,
                },
            )

    def defer(self, bond_id: str, declaration_id: str, amount: Money) -> DeferralResult:
        """Defer a declaration's duty against a bond, refusing an unusable bond."""
        bond = self.repos.billing.get_bond(bond_id)
        now = self.repos.session.clock.now()
        if not bond.is_usable_at(now):
            raise DutyloomError(
                ErrorCode.BOND_EXPIRED,
                "the bond is not usable: it has expired or is closed",
                details={"bond": bond.reference, "state": bond.state.value},
            )
        declaration = self.repos.declarations.get(declaration_id)
        self._require_same_trader(bond, declaration)
        if declaration.state in {DeclarationState.DRAFT, DeclarationState.VOID}:
            raise DutyloomError(
                ErrorCode.DECLARATION_NOT_OPEN,
                "duty can only be deferred on a lodged declaration",
                details={"state": declaration.state.value},
            )
        owed = self._deferrable(declaration_id)
        if amount.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "a deferral has to be a positive amount")
        if amount.cents > owed.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the deferral is larger than the duty still owed on this declaration",
                details={
                    "declaration": declaration.number,
                    "deferrable_cents": owed.cents,
                    "requested_cents": amount.cents,
                },
            )
        self.repos.billing.record_deferral(bond_id, declaration_id, amount)
        return DeferralResult(bond=self.repos.billing.get_bond(bond_id), deferred=amount)

    def _deferrable(self, declaration_id: str) -> Money:
        """The duty still owed on a declaration, less what is already deferred.

        Duty, not the whole charge: a bond stands against the customs duty, and the tax and fees
        on the same declaration are collected, not deferred - "Defer duty against a bond" is what
        the bond itself says (defect 16). Reading the charge let a bond draw more than the duty it
        answers for, and left the tax looking covered when nobody had paid it.

        Without the deferral subtraction, one declaration could draw a bond twice for the same
        duty and the bond would look spent while the ledger shows the charge covered.
        """
        declaration = self.repos.declarations.get(declaration_id)
        assessment = self.repos.assessments.current_for_declaration(declaration.id)
        if assessment is None:
            return Money.zero()
        remaining = min(self.repos.assessments.remaining_cents(assessment.id), assessment.duty.cents)
        deferred = self.repos.billing.open_deferrals(declaration.id).cents
        return Money(max(0, remaining - deferred))

    def settle(self, bond_id: str, amount: Money, *, at: datetime | None = None) -> Bond:
        """Release deferred room once the duty has been paid."""
        return self.repos.billing.release_bond(bond_id, amount, at=at)

    def extend_transit(self, transit_id: str, *, days: int, reason: str) -> TransitMovement:
        """Push a bonded movement's deadline out when the authority grants an extension.

        A movement that runs past its deadline turns into a debt the bond answers for, and it does
        so silently - nothing in the declaration changes when the clock runs out. An extension is
        therefore a decision with a reason attached, it can only move the deadline forward, and a
        movement that is already closed has no deadline to move.
        """
        note = require_reason(
            reason, message="extending a movement needs the reason it was granted", **{"transit": transit_id}
        )
        if days < 1:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "an extension has to move the deadline forward by at least one day",
                details={"transit": transit_id, "days": days},
            )
        movement = self.repos.billing.get_transit(transit_id)
        if movement.state is TransitState.CLOSED:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this movement is closed, so it has no deadline to move",
                details={"transit": transit_id},
            )
        return self.repos.billing.set_transit_deadline(
            transit_id, movement.deadline_at + timedelta(days=days), reason=note
        )

    def open_transit(
        self, *, declaration_id: str, bond_id: str, destination: str, days: int
    ) -> TransitMovement:
        if days < 1:
            raise DutyloomError(ErrorCode.INVALID_INPUT, "a transit deadline must be at least one day away")
        bond = self.repos.billing.get_bond(bond_id)
        declaration = self.repos.declarations.get(declaration_id)
        now = self.repos.session.clock.now()
        if not bond.is_usable_at(now):
            raise DutyloomError(
                ErrorCode.BOND_EXPIRED,
                "the bond backing this movement is not usable",
                details={"bond": bond.reference},
            )
        self._require_same_trader(bond, declaration)
        if declaration.state is DeclarationState.VOID:
            raise DutyloomError(
                ErrorCode.DECLARATION_NOT_OPEN,
                "a voided declaration cannot open a bonded movement",
                details={"declaration": declaration.number},
            )
        if self.repos.billing.open_transits_for(declaration.id):
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this declaration already has an open bonded movement",
                details={"declaration": declaration.number},
            )
        deadline = now + timedelta(days=days)
        return self.repos.billing.open_transit(declaration_id, bond_id, destination, deadline)

    def close_transit(self, transit_id: str, *, arrived_at: datetime | None = None) -> TransitMovement:
        return self.repos.billing.close_transit(
            transit_id, arrived_at or self.repos.session.clock.now(), explicit=arrived_at is not None
        )

    def overdue_transits(self) -> list[TransitMovement]:
        now = self.repos.session.clock.now()
        return [movement for movement in self.repos.billing.open_transits() if movement.is_overdue(now)]

    def expire(self) -> list[TransitMovement]:
        return self.repos.billing.expire_transits(self.repos.session.clock.now())
