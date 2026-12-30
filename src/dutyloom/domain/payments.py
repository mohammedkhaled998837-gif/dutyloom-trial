"""Recording money and allocating it to assessments.

A payment arrives against a trader. Allocation walks that trader's outstanding
final assessments oldest first, applies as much as each needs, and stops when the
money runs out. Whatever is left is reported as an unallocated credit rather than
being hidden - a partial answer is reported as partial, never as success.

A declaration becomes ``paid`` only when its assessment's total is fully
allocated; that transition is the reason allocation lives in the domain and not
in a report.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger import balance_for
from dutyloom.ledger.balances import unpaid_layers
from dutyloom.money import Money, require_positive
from dutyloom.spec.assessments import Assessment
from dutyloom.spec.billing import Payment, PaymentAllocation
from dutyloom.spec.enums import DeclarationState, PaymentMethod
from dutyloom.store.audit_repo import AuditFilter
from dutyloom.store.billing_repo import PaymentDraft


@dataclass(frozen=True)
class AllocationOutcome:
    """One allocation applied by the service."""

    assessment_id: str
    declaration_number: str
    amount: Money

    def to_dict(self) -> dict[str, object]:
        return {
            "assessment_id": self.assessment_id,
            "declaration": self.declaration_number,
            "amount": self.amount.format(symbol="$"),
        }


@dataclass
class PaymentResult:
    """The payment, what it settled, and what is left over."""

    payment: Payment
    allocations: list[AllocationOutcome] = field(default_factory=list)
    unallocated: Money = field(default_factory=Money.zero)
    settled_declarations: list[str] = field(default_factory=list)

    @property
    def is_partial(self) -> bool:
        return self.unallocated.cents > 0

    def to_dict(self) -> dict[str, object]:
        return {
            "payment": self.payment.to_dict(),
            "allocations": [allocation.to_dict() for allocation in self.allocations],
            "unallocated": self.unallocated.format(symbol="$"),
            "settled_declarations": self.settled_declarations,
            "partial": self.is_partial,
        }


class PaymentService:
    """Records payments and settles the assessments they cover."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos
        self.declarations = DeclarationService(repos)

    def record(
        self,
        *,
        trader_id: str,
        amount: Money,
        method: PaymentMethod,
        received_at: datetime,
        reference: str | None = None,
        notes: str | None = None,
        auto_allocate: bool = True,
    ) -> PaymentResult:
        trader = self.repos.traders.get(trader_id)
        require_positive(amount, what="payment")
        payment = self.repos.billing.record_payment(
            PaymentDraft(
                trader_id=trader.id,
                amount=amount,
                method=method,
                received_at=received_at,
                reference=reference,
                notes=notes,
            )
        )
        result = PaymentResult(payment=payment, unallocated=self.repos.billing.unallocated(payment.id))
        if auto_allocate:
            self.allocate_all(result, at_receipt=True)
        return result

    def _distribution(self, trader_id: str, budget: Money) -> list[tuple[Assessment, Money]]:
        """Spend oldest principal first across declarations, then combine each posting."""
        queue = [
            (at, assessment, cents)
            for assessment in self.repos.assessments.outstanding(trader_id)
            for at, cents in unpaid_layers(self.repos, assessment)
        ]
        left = budget.cents
        by_charge: dict[Assessment, int] = {}
        for _, assessment, cents in sorted(queue, key=lambda layer: layer[0]):
            if left <= 0:
                break
            taken = min(left, cents)
            by_charge[assessment] = by_charge.get(assessment, 0) + taken
            left -= taken
        return [(assessment, Money(cents)) for assessment, cents in by_charge.items()]

    def allocate_all(
        self, result: PaymentResult, *, max_amount: Money | None = None, at_receipt: bool = False
    ) -> PaymentResult:
        """Apply the payment's remaining money across the trader's open assessments."""
        budget = result.unallocated if max_amount is None else max_amount
        for assessment, applied in self._distribution(result.payment.trader_id, budget):
            self.repos.billing.allocate(
                result.payment.id,
                assessment.id,
                applied,
                applied_at=result.payment.received_at if at_receipt else None,
            )
            result.allocations.append(
                AllocationOutcome(
                    assessment_id=assessment.id,
                    declaration_number=self._declaration_number(assessment),
                    amount=applied,
                )
            )
            result.unallocated = Money(result.unallocated.cents - applied.cents)
            if self.balance_of(assessment).cents == 0:
                self._settle(assessment, result)
        return result

    def paid_by(self, assessment_id: str) -> dict[str, object]:
        """Which payments covered one charge, and how much of each landed on it.

        The charge-side view of the ledger. A trader disputing a balance asks who paid it and
        when, and the answer is the allocations against the assessment - not the payments the
        trader sent, because a payment can be split across charges and a charge can be covered
        by several payments.
        """
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        allocations = self.repos.billing.allocations_for(assessment.id)
        covered = Money(sum(allocation.amount.cents for allocation in allocations))
        rows = []
        for allocation in allocations:
            payment = self.repos.billing.get_payment(allocation.payment_id)
            rows.append(
                {
                    "payment": payment.id,
                    "method": payment.method.value,
                    "reference": payment.reference,
                    "received_at": payment.received_at.isoformat(),
                    "amount": allocation.amount.format(symbol="$"),
                    "reversed": payment.is_reversed,
                }
            )
        return {
            "declaration": declaration.number,
            "assessment": assessment.id,
            "total": assessment.total.format(symbol="$"),
            "covered": covered.format(symbol="$"),
            "remaining": Money(self.repos.assessments.remaining_cents(assessment.id)).format(symbol="$"),
            "payments": len(rows),
            "rows": rows,
        }

    def history(self, payment_id: str, *, limit: int | None = None) -> dict[str, object]:
        """Everything that happened to one payment, oldest first.

        Money moves more often than a payment row shows: it is allocated to a charge, taken
        off it again, allocated somewhere else, and sometimes reversed. Reading the allocations
        and the audit trail beside each other is how a broker answers the trader who asks where
        their money went, and in what order.
        """
        payment = self.repos.billing.get_payment(payment_id)
        allocations = self.repos.billing.allocations_for_payment(payment.id)
        events = self.repos.audit.all(AuditFilter(entity="payment", entity_id=payment.id, limit=limit))
        return {
            "payment": payment.id,
            "trader": self.repos.traders.get(payment.trader_id).code,
            "amount": payment.amount.format(symbol="$"),
            "unallocated": self.repos.billing.unallocated(payment.id).format(symbol="$"),
            "reversed": payment.is_reversed,
            "allocations": [allocation.to_dict() for allocation in allocations],
            "events": [
                {"at": event.at.isoformat(), "action": event.action, "actor": event.actor}
                for event in sorted(events, key=lambda item: item.at)
            ],
            "event_count": len(events),
        }

    def _require_max_amount(self, max_amount: Money, payment_id: str) -> None:
        """Refuse a capped application that would apply nothing.

        The plan of an application and the application itself both bounded the amount, in the
        same words with a different id in the details. The bound belongs in one place.
        """
        if max_amount.cents <= 0:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the amount to apply has to be more than nothing",
                details={"payment": payment_id},
            )

    def _allocatable(self, payment_id: str) -> tuple[Payment, Money]:
        """The payment and the money still free on it, or the refusal both callers give.

        Spreading the credit and previewing the spread ask the same two questions - was this
        payment reversed, and does it still hold anything - and each wrote them out.
        """
        payment = self.repos.billing.get_payment(payment_id)
        if payment.is_reversed:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this payment was reversed; there is no money to allocate",
                details={"payment": payment.id},
            )
        unallocated = self.repos.billing.unallocated(payment.id)
        if unallocated.cents <= 0:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "this payment has nothing left to allocate",
                details={"payment": payment.id, "amount": payment.amount.format()},
            )
        return payment, unallocated

    def allocate_credit(self, payment_id: str, *, max_amount: Money | None = None) -> PaymentResult:
        """Spread a payment's unallocated money across the trader's charges, oldest first.

        A payment can end up carrying free money: it was recorded without allocation, the
        declaration it was applied to was voided, or an amendment shrank a charge it had already
        covered. That credit is the trader's, and leaving it sitting on the payment means the
        ageing report chases charges the money in hand already answers. Oldest first is the same
        order the ledger reads, so the money settles what has been owed longest.
        """
        payment, unallocated = self._allocatable(payment_id)
        result = PaymentResult(payment=payment, unallocated=unallocated)
        return self.allocate_all(result, max_amount=max_amount)

    def plan_credit(self, payment_id: str, *, max_amount: Money | None = None) -> PaymentResult:
        """What spreading this payment would settle: the spread itself, undone.

        The plan and the run used to be two walks of the same queue. The plan is now the run
        inside a savepoint, so a plan that names a charge is a plan the allocation reaches.
        """
        with self.repos.session.savepoint():
            if max_amount is None:
                return self.allocate_credit(payment_id)
            self._require_max_amount(max_amount, payment_id)
            return self.allocate_credit(payment_id, max_amount=max_amount)

    def preview_credit(self, payment_id: str, *, max_amount: Money | None = None) -> PaymentResult:
        """What applying this payment would settle, in the order it would settle it.

        Recording a payment that arrives without instructions means the money goes wherever it is
        needed, and a broker wants to see that before it happens: which declarations, how much of
        each, and what would be left over. This walks the same queue as
        :meth:`allocate_credit` - oldest first, skipping charges nothing is owed on - and writes
        nothing, so the answer can be shown to a client and changed before it is committed.

        ``max_amount`` plans part of the credit, for the broker who is told to apply a specific
        sum and keep the rest back.
        """
        payment, unallocated = self._allocatable(payment_id)
        if max_amount is not None:
            self._require_max_amount(max_amount, payment.id)
            if max_amount.cents > unallocated.cents:
                raise DutyloomError(
                    ErrorCode.INVALID_INPUT,
                    "more than this payment still holds; the plan cannot apply what is not there",
                    details={
                        "payment": payment.id,
                        "unapplied": unallocated.format(),
                        "asked": max_amount.format(),
                    },
                )
        budget = unallocated if max_amount is None else max_amount
        result = PaymentResult(payment=payment, unallocated=unallocated)
        planned = 0
        for assessment, applied in self._distribution(payment.trader_id, budget):
            due = self.balance_of(assessment)
            number = self._declaration_number(assessment)
            result.allocations.append(
                AllocationOutcome(assessment_id=assessment.id, declaration_number=number, amount=applied)
            )
            if applied.cents == due.cents:
                result.settled_declarations.append(number)
            planned += applied.cents
        # What is left on the payment is the credit less what the plan would apply.
        result.unallocated = Money(unallocated.cents - planned)
        return result

    def plan_apply(self, payment_id: str, assessment_id: str, amount: Money) -> dict[str, object]:
        """What applying this amount would leave behind: the apply itself, undone.

        The plan used to be a second reading of the rules - the trader check, the reversal, the
        amount against what the payment holds, the amount against what the charge owes. Four
        rules, one copy, and every one of them able to drift from the apply it claimed to
        describe. The plan now runs the apply inside a savepoint and reports the balances it
        would leave, so a plan that says the money lands is a plan the apply agrees with.
        """
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        payment = self.repos.billing.get_payment(payment_id)
        due = self.balance_of(assessment)
        unapplied = self.repos.billing.unallocated(payment.id)
        with self.repos.session.savepoint():
            self.apply_to_assessment(payment_id, assessment_id, amount)
        after = Money(due.cents - amount.cents)
        return {
            "payment": payment.reference or payment.id,
            "declaration": declaration.number,
            "amount": amount.format(symbol="$"),
            "outstanding_before": due.format(symbol="$"),
            "outstanding_after": after.format(symbol="$"),
            "unapplied_after": Money(unapplied.cents - amount.cents).format(symbol="$"),
            "settles": after.cents == 0,
            "dry_run": True,
        }

    def apply_to_assessment(self, payment_id: str, assessment_id: str, amount: Money) -> PaymentAllocation:
        """Apply a specific amount to a specific assessment, refusing an overpayment."""
        assessment = self.repos.assessments.get(assessment_id)
        payment = self.repos.billing.get_payment(payment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        if payment.trader_id != declaration.trader_id:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "this payment belongs to another trader; its money cannot settle this charge",
                details={
                    "payment": payment_id,
                    "payment_trader": payment.trader_id,
                    "declaration": declaration.number,
                },
            )
        due = self.balance_of(assessment)
        if amount.cents > due.cents:
            raise DutyloomError(
                ErrorCode.PAYMENT_EXCEEDS_BALANCE,
                "the amount is more than this assessment still owes",
                details={
                    "assessment_id": assessment_id,
                    "outstanding_cents": due.cents,
                    "requested_cents": amount.cents,
                },
            )
        allocation = self.repos.billing.allocate(payment_id, assessment_id, amount)
        if self.balance_of(assessment).cents == 0:
            self._settle(assessment, None)
        return allocation

    def release_allocation(self, payment_id: str, assessment_id: str, amount: Money) -> Money:
        """Take money off a charge it was wrongly applied to.

        Refused once the declaration is paid: releasing there would leave a declaration
        that says it was settled with nothing behind it, and the honest record of money
        that should not have settled anything is a reversal, which has its own reason and
        its own audit trail.
        """
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        if declaration.state is DeclarationState.PAID:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this declaration is paid; reverse the payment instead of moving the money",
                details={"declaration": declaration.number},
            )
        return self.repos.billing.release(payment_id, assessment_id, amount)

    def reverse(self, payment_id: str, *, reason: str) -> Payment:
        """Take back a payment the bank returned, undoing what it settled.

        A bounced cheque is not a data-entry mistake: the money really did arrive
        and then really did leave. The payment stays on the record, marked as
        reversed, and every allocation it made is undone, which puts the
        declarations it paid back to assessed and owing. A declaration that was
        already released is refused, because the goods are gone and unwinding
        that needs a person, not a command.
        """
        note = require_reason(
            reason, message="a reversal needs a reason for the audit trail", **{"payment": payment_id}
        )
        payment = self.repos.billing.get_payment(payment_id)
        self.repos.billing.require_not_reversed(payment)
        allocations = self.repos.billing.allocations_for_payment(payment.id)
        for allocation in allocations:
            assessment = self.repos.assessments.get(allocation.assessment_id)
            declaration = self.repos.declarations.get(assessment.declaration_id)
            if declaration.state is DeclarationState.RELEASED:
                raise DutyloomError(
                    ErrorCode.INVALID_TRANSITION,
                    "a released declaration cannot be unpaid; amend it instead",
                    details={"declaration": declaration.number, "payment": payment.id},
                )
        unused = payment.amount.cents - sum(item.amount.cents for item in allocations)
        if unused > self.repos.billing.unallocated(payment.id).cents:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION, "this payment backs a refund and cannot be reversed"
            )
        self.repos.billing.clear_allocations(payment.id)
        for allocation in allocations:
            assessment = self.repos.assessments.get(allocation.assessment_id)
            declaration = self.repos.declarations.get(assessment.declaration_id)
            if declaration.state is DeclarationState.PAID:
                self.repos.declarations.update_state(
                    declaration.id,
                    DeclarationState.ASSESSED,
                    payload={"reversed_payment": payment.id},
                )
        return self.repos.billing.reverse_payment(payment.id, reason=note, at=self.repos.session.clock.now())

    def balance_of(self, assessment: Assessment) -> Money:
        """What the charge still owes, read from the ledger of record.

        It used to subtract only the allocations, so money went onto a charge that had been
        written off. Recoveries have their own command.
        """
        return balance_for(self.repos, assessment).outstanding

    def _settle(self, assessment: Assessment, result: PaymentResult | None) -> None:
        declaration = self.repos.declarations.get(assessment.declaration_id)
        # Lodged and assessed both owe the money, and a declaration paid in full
        # while lodged would otherwise never reach paid or be releasable.
        if declaration.owes_the_money:
            self.declarations.mark_paid(declaration.id)
            if result is not None:
                result.settled_declarations.append(declaration.number)

    def _declaration_number(self, assessment: Assessment) -> str:
        return self.repos.declarations.get(assessment.declaration_id).number
