"""Taking money off a charge it was never meant to settle.

A payment allocated to the wrong declaration is a bookkeeping mistake, not a money mistake: the
bank's money is real and stays on the trader's account, only the link to the charge was wrong. So
the correction removes that link and nothing else - the payment stays, its other allocations stay,
and the money it no longer claims comes back as unapplied.

Three things can go wrong, and each is refused rather than repaired silently:

* a reversed payment allocates nothing, because its allocations were removed when it was reversed;
* an allocation the payment never made cannot be taken off it;
* a payment with two allocations against the same charge needs the caller to say which one, since
  guessing would move the wrong money.

What happens to the charge afterwards is arithmetic, not a decision: its outstanding goes back up
by the amount taken off, which is what the balance rule in :mod:`dutyloom.ledger.balances` already
says. The declaration's state is left alone - a declaration marked paid that is no longer paid
shows up as outstanding in every report, and that is the honest answer until someone decides what
to do about it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger.balances import balance_for
from dutyloom.money import Money
from dutyloom.spec.billing import PaymentAllocation

__all__ = ["PaymentUnallocation", "UnallocationResult"]


@dataclass(frozen=True)
class UnallocationResult:
    """The allocation that went, and what the payment and the charge look like now."""

    allocation: PaymentAllocation
    payment_reference: str
    trader: str
    declaration: str
    unapplied: Money
    outstanding: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "payment": self.payment_reference,
            "trader": self.trader,
            "declaration": self.declaration,
            "amount": self.allocation.amount.format(symbol="$"),
            "unapplied": self.unapplied.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
        }


class PaymentUnallocation:
    """Removes one allocation from a payment."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def unallocate(
        self,
        *,
        payment_id: str,
        reason: str,
        allocation_id: str | None = None,
        declaration_number: str | None = None,
    ) -> UnallocationResult:
        """Take one allocation off a payment and leave the money unapplied."""
        note = (reason or "").strip()
        if not note:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "taking money off a charge needs a reason: it stays on the audit trail",
                details={"payment": payment_id},
            )
        payment = self.repos.billing.get_payment(payment_id)
        if payment.is_reversed:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this payment was reversed; it holds no allocations to take off",
                details={"payment": payment.reference},
            )
        if allocation_id is None and declaration_number is None:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "say which charge to take the money off",
                details={"payment": payment.reference},
            )
        allocation = (
            self.repos.billing.get_allocation(allocation_id)
            if allocation_id is not None
            else self._by_declaration(payment.id, declaration_number or "")
        )
        if allocation.payment_id != payment.id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "that allocation belongs to another payment",
                details={"payment": payment.reference, "allocation": allocation.id},
            )
        self.repos.billing.remove_allocation(allocation.id)
        self.repos.session.record(
            "payment",
            payment.id,
            "unallocate",
            {
                "allocation": allocation.id,
                "assessment": allocation.assessment_id,
                "amount_cents": allocation.amount.cents,
                "reason": note,
            },
        )
        assessment = self.repos.assessments.get(allocation.assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        return UnallocationResult(
            allocation=allocation,
            payment_reference=payment.reference or payment.id,
            trader=self.repos.traders.get(payment.trader_id).code,
            declaration=declaration.number,
            unapplied=self.repos.billing.unallocated(payment.id),
            outstanding=balance_for(self.repos, assessment).outstanding,
        )

    def _by_declaration(self, payment_id: str, number: str) -> PaymentAllocation:
        """The one allocation this payment made against that declaration."""
        declaration = self.repos.declarations.require_by_number(number)
        current = self.repos.assessments.current_for_declaration(declaration.id)
        if current is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "that declaration has no assessment, so nothing was allocated to it",
                details={"declaration": declaration.number},
            )
        matches = [
            allocation
            for allocation in self.repos.billing.allocations_for_payment(payment_id)
            if allocation.assessment_id == current.id
        ]
        if not matches:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "this payment allocated nothing to that declaration",
                details={"payment": payment_id, "declaration": declaration.number},
            )
        if len(matches) > 1:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this payment allocated to that declaration more than once; name the allocation",
                details={"payment": payment_id, "allocations": [row.id for row in matches]},
            )
        return matches[0]
