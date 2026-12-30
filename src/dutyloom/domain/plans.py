"""Opening and paying a plan: the arithmetic a broker and an authority agreed.

The split is the interesting part. A balance of 10,000 cents over three
instalments is 3,333, 3,333 and 3,334 - the remainder goes on the last one, so the
instalments add up to the balance exactly. Every alternative leaves a cent owing
for ever, or pays a cent too many, and both are the kind of error an auditor finds
months later.

Paying an instalment goes through the ordinary allocation path: the money is
allocated to the assessment and only then recorded against the instalment. The plan
therefore cannot claim money the assessment never received.
"""

from __future__ import annotations

from datetime import date, timedelta

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.spec.plans import Instalment, PaymentPlan

MIN_INSTALMENTS = 1
MAX_INSTALMENTS = 24
DEFAULT_INTERVAL_DAYS = 30


def split_balance(balance: Money, count: int) -> list[Money]:
    """Split a balance into ``count`` instalments whose sum is exact."""
    if count < MIN_INSTALMENTS or count > MAX_INSTALMENTS:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            f"a plan holds between {MIN_INSTALMENTS} and {MAX_INSTALMENTS} instalments",
            details={"instalments": count},
        )
    if balance.cents <= 0:
        raise DutyloomError(
            ErrorCode.INVALID_MONEY,
            "a plan needs something to pay",
            details={"balance": balance.format()},
        )
    if count > balance.cents:
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "more instalments than cents would make a zero instalment",
            details={"instalments": count, "cents": balance.cents},
        )
    base = balance.cents // count
    remainder = balance.cents - base * count
    parts = [Money(base) for _ in range(count)]
    parts[-1] = Money(base + remainder)
    return parts


class PlanService:
    """Opens plans and records what is paid against them."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def _require_interval(self, interval_days: int) -> None:
        """Refuse instalments that are not at least a day apart.

        Opening a plan and replacing one both split a balance over dated instalments, and both
        wrote the rule out. Two instalments due the same day are one instalment the desk will
        chase twice.
        """
        if interval_days < 1:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "instalments have to be at least a day apart",
                details={"interval_days": interval_days},
            )

    def _require_live(self, plan: PaymentPlan) -> None:
        """Refuse a plan that was cancelled or paid out, in the words both callers use."""
        plan.require_not_cancelled()
        if plan.is_settled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this plan is paid out; there is nothing to reschedule",
                details={"plan": plan.id},
            )

    def open_plan(
        self,
        assessment_id: str,
        *,
        count: int,
        first_due: date,
        interval_days: int = DEFAULT_INTERVAL_DAYS,
    ) -> PaymentPlan:
        """Split an assessment's unpaid balance over dated instalments."""
        self._require_interval(interval_days)
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        if declaration.is_held:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "a declaration under inspection cannot be put on a plan",
                details={"declaration": declaration.number},
            )
        balance = balance_for(self.repos, assessment).outstanding
        if balance.cents <= 0:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this charge owes nothing, so there is nothing to schedule",
                details={"assessment": assessment.id},
            )
        schedule = [
            (first_due + timedelta(days=interval_days * index), amount)
            for index, amount in enumerate(split_balance(balance, count))
        ]
        return self.repos.plans.create(assessment.id, schedule)

    def replace_plan(
        self,
        plan_id: str,
        *,
        count: int,
        first_due: date,
        interval_days: int = DEFAULT_INTERVAL_DAYS,
        reason: str,
    ) -> PaymentPlan:
        """Call an agreement off and put the same balance on a new schedule, in one act.

        A renegotiation is two things that must not be half done: the old schedule stops and a new
        one starts. Done by hand, a failure between the two leaves either a cancelled plan with no
        replacement - a balance nobody is scheduled to pay - or two live plans on one charge, and
        the desk chases both. The new plan covers what is still owed on the assessment, so what was
        already paid is not asked for twice.
        """
        note = require_reason(
            reason, message="replacing a plan needs the reason it was renegotiated", **{"plan": plan_id}
        )
        plan = self.repos.plans.get(plan_id)
        self._require_live(plan)
        self._require_interval(interval_days)
        assessment = self.repos.assessments.get(plan.assessment_id)
        balance = balance_for(self.repos, assessment).outstanding
        if balance.cents <= 0:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this charge owes nothing, so there is nothing to schedule",
                details={"assessment": assessment.id},
            )
        schedule = [
            (first_due + timedelta(days=interval_days * index), amount)
            for index, amount in enumerate(split_balance(balance, count))
        ]
        return self.repos.plans.replace(plan_id, schedule, reason=f"replaced: {note}")

    def close_plan(self, plan_id: str) -> PaymentPlan:
        """Close a plan whose every instalment has been paid.

        A settled plan is finished, not open: leaving it on the working list keeps the desk
        chasing instalments that are already paid, and the store refuses to close one that is
        not settled so this cannot be used to bury an owing plan.
        """
        return self.repos.plans.close(plan_id)

    def cancel_plan(self, plan_id: str, *, reason: str) -> PaymentPlan:
        """Call the agreement off, keeping every instalment that was paid.

        A plan the trader stopped honouring has to leave the open book, or the desk keeps
        chasing a schedule nobody is on any more. What was paid stays on the record: cancelling
        an agreement does not refund it, and the balance it was covering goes back to being
        simply owed.
        """
        note = require_reason(
            reason, message="cancelling a plan needs the reason it was called off", **{"plan": plan_id}
        )
        return self.repos.plans.cancel(plan_id, reason=note)

    def move_instalment(
        self, plan_id: str, *, sequence: int, due_on: date, reason: str
    ) -> tuple[Instalment, PaymentPlan]:
        """Reschedule one unpaid instalment, with the reason on the record."""
        note = require_reason(
            reason,
            message="moving an instalment needs a reason: somebody agreed to this",
            **{"plan": plan_id},
        )
        plan = self.repos.plans.get(plan_id)
        instalment = self._instalment_of(plan, sequence)
        moved = self.repos.plans.move_instalment(instalment.id, due_on, reason=note)
        return moved, self.repos.plans.get(plan_id)

    def shift_plan(
        self, plan_id: str, *, days: int, reason: str, from_sequence: int | None = None
    ) -> PaymentPlan:
        """Move every instalment still owing by the same number of days.

        When a client asks for time they are asking about the whole remaining schedule, not one
        date at a time: shifting the parts one by one keeps the gaps between them, which is the
        agreement, and a request that takes four CLI calls is one somebody abandons halfway. Paid
        instalments stay where they are - their dates are part of what happened - and the amounts
        do not move, because a request for time is a request about dates.
        """
        note = require_reason(
            reason, message="shifting a plan needs the reason it was agreed", **{"plan": plan_id}
        )
        if days == 0:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a shift of zero days moves nothing",
                details={"plan": plan_id},
            )
        plan = self.repos.plans.get(plan_id)
        if plan.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this plan was cancelled; there is nothing to reschedule",
                details={"plan": plan_id},
            )
        owing = [instalment for instalment in plan.instalments if not instalment.is_paid]
        if from_sequence is not None:
            owing = [instalment for instalment in owing if instalment.sequence >= from_sequence]
            if not owing:
                raise DutyloomError(
                    ErrorCode.NOT_FOUND,
                    "no unpaid instalment at or after that sequence",
                    details={"plan": plan_id, "from": from_sequence},
                )
        if not owing:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "every instalment on this plan is paid, so there is nothing to shift",
                details={"plan": plan_id},
            )
        for instalment in owing:
            self.repos.plans.move_instalment(
                instalment.id, instalment.due_on + timedelta(days=days), reason=note
            )
        return self.repos.plans.get(plan_id)

    def amend_instalment(
        self, plan_id: str, *, sequence: int, amount: Money, reason: str
    ) -> tuple[Instalment, PaymentPlan]:
        """Move money between two unpaid instalments, so the plan still adds up.

        A client who can pay more next month and less this month is asking for the same
        total on a different shape. Changing one instalment alone would change what the
        agreement is worth, so the difference lands on the next instalment that can take
        it, and a plan with nowhere to put the difference is refused.
        """
        note = require_reason(
            reason,
            message="changing an instalment needs a reason: somebody agreed to this",
            **{"plan": plan_id},
        )
        plan = self.repos.plans.get(plan_id)
        if plan.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this plan was cancelled; there is nothing to amend",
                details={"plan": plan_id},
            )
        target = self._instalment_of(plan, sequence)
        if amount.cents < target.paid.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the instalment cannot be worth less than what was already paid on it",
                details={"instalment": target.id, "paid": target.paid.format()},
            )
        delta = amount.cents - target.amount.cents
        if delta == 0:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "that is the amount it already has",
                details={"instalment": target.id},
            )
        partner = self._partner_for(plan, target, delta)
        self.repos.plans.set_instalment_amount(target.id, amount)
        self.repos.plans.set_instalment_amount(partner.id, Money(partner.amount.cents - delta))
        self.repos.plans.record_amend(plan.id, target.id, partner.id, delta, note)
        return self.repos.plans.get_instalment(target.id), self.repos.plans.get(plan_id)

    def _partner_for(self, plan: PaymentPlan, target: Instalment, delta: int) -> Instalment:
        """The next unpaid instalment that can absorb the difference."""
        for candidate in plan.instalments:
            if candidate.id == target.id or candidate.is_paid:
                continue
            if candidate.amount.cents - delta > candidate.paid.cents:
                return candidate
        raise DutyloomError(
            ErrorCode.CONFLICT,
            "no other unpaid instalment can take the difference, so the plan would stop adding up",
            details={"plan": plan.id, "instalment": target.id},
        )

    def pay_off(self, plan_id: str, *, payment_id: str) -> tuple[list[Instalment], PaymentPlan]:
        """Settle every instalment still owing from one payment.

        A trader who comes into the money pays the plan off in one go, and doing it an
        instalment at a time is where a part gets missed: the plan sits one short, the
        schedule keeps sending reminders and the ageing report counts a balance that has
        been paid. The payment has to cover the whole remainder - a plan half paid off is
        not a payoff, and the instalments are what the schedule is made of - and each
        instalment is paid through the same path as a single payment, so the ledger, the
        declaration and the plan cannot disagree about what was settled.
        """
        plan = self.repos.plans.get(plan_id)
        if plan.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this plan was cancelled; there is nothing to pay off",
                details={"plan": plan_id},
            )
        plan.require_next_due()
        unallocated = self.repos.billing.unallocated(payment_id)
        if unallocated.cents < plan.outstanding.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the payment does not cover what the plan still owes",
                details={
                    "plan": plan_id,
                    "outstanding": plan.outstanding.format(),
                    "available": unallocated.format(),
                },
            )
        paid: list[Instalment] = []
        for instalment in plan.instalments:
            if instalment.outstanding.cents <= 0:
                continue
            recorded, _ = self.pay_instalment(
                plan_id,
                sequence=instalment.sequence,
                payment_id=payment_id,
                amount=instalment.outstanding,
            )
            paid.append(recorded)
        return paid, self.repos.plans.get(plan_id)

    def pay_instalment(
        self,
        plan_id: str,
        *,
        sequence: int,
        payment_id: str,
        amount: Money,
    ) -> tuple[Instalment, PaymentPlan]:
        """Allocate a payment to the assessment, then record it on the instalment."""
        plan = self.repos.plans.get(plan_id)
        instalment = self._instalment_of(plan, sequence)
        instalment.require_take(amount)
        self.repos.billing.allocate(payment_id, plan.assessment_id, amount)
        updated = self.repos.plans.record_instalment_payment(instalment.id, amount)
        if self.repos.assessments.remaining_cents(plan.assessment_id) == 0:
            declaration = self.repos.declarations.get(
                self.repos.assessments.get(plan.assessment_id).declaration_id
            )
            if declaration.owes_the_money:
                DeclarationService(self.repos).mark_paid(declaration.id)
        refreshed = self.repos.plans.get(plan_id)
        if refreshed.is_settled:
            refreshed = self.repos.plans.close(plan_id)
        return updated, refreshed

    def _instalment_of(self, plan: PaymentPlan, sequence: int) -> Instalment:
        """The instalment a command named by its sequence, or the refusal every command gives.

        Three commands walk the plan looking for one sequence number, and each wrote the same
        lines and the same refusal. The refusal belongs beside the walk.
        """
        found = next((item for item in plan.instalments if item.sequence == sequence), None)
        if found is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND,
                "this plan has no such instalment",
                details={"plan": plan.id, "sequence": sequence},
            )
        return found


__all__ = ["DEFAULT_INTERVAL_DAYS", "MAX_INSTALMENTS", "MIN_INSTALMENTS", "PlanService", "split_balance"]
