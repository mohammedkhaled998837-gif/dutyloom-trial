"""Writing off a balance, and the rule that keeps it honest.

A write-off can never exceed what is still owed: the point of the record is that a
real charge stopped being collectable, not that the ledger was told a convenient
number. It is refused on a voided declaration for the same reason - there is no
charge to abandon.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.domain.context import Repos
from dutyloom.domain.payments import PaymentService
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import PaymentMethod
from dutyloom.spec.write_offs import WriteOff


class WriteOffService:
    """Abandons a balance on the record, with the reason and the actor."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def recover(
        self,
        assessment_id: str,
        *,
        amount: Money,
        method: PaymentMethod,
        received_at: datetime,
        reference: str | None = None,
    ) -> WriteOff:
        """Take money for a debt that was given up, and stop calling it abandoned.

        The customer paid after all. The money is recorded as the payment it is, and
        the write-off shrinks by the same amount, so the charge is never reduced
        twice: once as abandoned and once as collected.
        """
        self.repos.session.require_occurred(received_at)
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        written = [row for row in self.repos.write_offs.for_assessment(assessment.id) if not row.restored]
        unrecovered = sum(row.unrecovered.cents for row in written)
        if unrecovered <= 0:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "nothing on this declaration was written off, so nothing can be recovered",
                details={"declaration": declaration.number},
            )
        self.repos.write_offs.require_recovery_total(unrecovered, amount, declaration.number)
        remaining = amount.cents
        for row in written:
            if remaining <= 0:
                break
            take = min(remaining, row.unrecovered.cents)
            if take:
                self.repos.write_offs.recover(row.id, Money(take), received_at=received_at)
                remaining -= take
        PaymentService(self.repos).record(
            trader_id=declaration.trader_id,
            amount=amount,
            method=method,
            received_at=received_at,
            reference=reference,
            notes="recovery of a written-off balance",
        )
        return self.repos.write_offs.for_assessment(assessment.id)[-1]

    def restore(self, assessment_id: str, *, reason: str) -> list[WriteOff]:
        """Undo a write-off that should not have happened, and owe the debt again."""
        note = require_reason(
            reason,
            message="undoing a write-off needs a reason: somebody has to be able to read why",
            **{"assessment": assessment_id},
        )
        return self.repos.write_offs.restore(assessment_id, note)

    def write_off(
        self,
        assessment_id: str,
        *,
        amount: Money,
        reason: str,
        approved_by: str | None = None,
    ) -> WriteOff:
        note = require_reason(
            reason,
            message="a write-off needs a reason: somebody decided this debt would not be paid",
            **{"assessment": assessment_id},
        )
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        balance = balance_for(self.repos, assessment)
        if balance.voided:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "a voided declaration owes nothing, so there is nothing to write off",
                details={"declaration": declaration.number},
            )
        disputed = self.repos.disputes.open_for(assessment.id)
        if disputed is not None:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this charge is disputed: settle the argument before abandoning the debt",
                details={"declaration": declaration.number, "dispute": disputed.id},
            )
        if declaration.state.value == "on_hold":
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "this declaration is held: settle the inspection before abandoning the debt",
                details={"declaration": declaration.number, "hold_reason": declaration.hold_reason},
            )
        if amount.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "a write-off has to be a positive amount")
        if amount.cents > balance.outstanding.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the write-off is larger than the balance it abandons",
                details={
                    "declaration": declaration.number,
                    "outstanding": balance.outstanding.format(),
                    "requested": amount.format(),
                },
            )
        approver = self._approver(amount, approved_by)
        written = self.repos.write_offs.create(
            assessment_id=assessment.id,
            trader_id=declaration.trader_id,
            amount=amount,
            reason=note,
            actor=self.repos.actor,
            approved_by=approver,
        )
        self._settle_plan(assessment_id, declaration)
        return written

    def _settle_plan(self, assessment_id: str, declaration: Declaration) -> None:
        """Call off an instalment plan the write-off has just made pointless.

        A plan schedules money for a charge. Abandon the whole charge and the schedule
        keeps expecting money nobody will send: the forecast counts it, the action list
        chases it, and the broker is asked about a debt they already gave up on. A
        partial write-off leaves the plan alone - there is still something to collect.
        """
        # Read the balance again: the write-off that just landed is what may have
        # cleared it, and the balance taken before it cannot know that.
        if balance_for(self.repos, self.repos.assessments.get(assessment_id)).outstanding.cents:
            return
        plan = self.repos.plans.find_for_assessment(assessment_id)
        if plan is None or plan.is_cancelled or plan.is_settled:
            return
        self.repos.plans.cancel(
            plan.id,
            reason=f"balance written off on {declaration.number}",
        )

    def _approver(self, amount: Money, approved_by: str | None) -> str | None:
        """The second pair of eyes a large write-off needs, if the limit is set.

        A broker who can abandon any balance alone can hide a bad debt by calling it
        uncollectable. Above the configured limit the record has to name somebody else
        who agreed, and that somebody cannot be the person doing it.
        """
        limit = self.repos.settings.write_off_limit()
        if limit.cents == 0 or amount.cents <= limit.cents:
            return None
        if not approved_by:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a write-off above the limit needs a second approval",
                details={"limit": limit.format(), "requested": amount.format()},
            )
        if approved_by.strip() == self.repos.actor.strip():
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the approval has to come from somebody other than the person writing it off",
                details={"actor": self.repos.actor},
            )
        return approved_by.strip()
