"""Persistence for payment plans and their instalments."""

from __future__ import annotations

from datetime import date
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix
from dutyloom.money import Money
from dutyloom.spec.common import text_of
from dutyloom.spec.plans import Instalment, PaymentPlan
from dutyloom.store.db import Session

_PLAN_COLUMNS = "id, assessment_id, created_at, closed_at, cancelled_at, cancel_reason"
_INSTALMENT_COLUMNS = "id, plan_id, sequence, due_on, amount_cents, paid_cents"


class PlansRepo:
    """Reads and writes ``payment_plans`` and ``plan_instalments``."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def require_schedule(self, schedule: list[tuple[date, Money]], **where: str) -> None:
        """Refuse a plan with no instalments, whoever is writing it.

        Opening a plan and renegotiating one both refused an empty schedule in the same words
        with a different detail key. The rule belongs beside the write.
        """
        if schedule:
            return
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "a payment plan needs at least one instalment",
            details=dict(where),
        )

    def create(self, assessment_id: str, schedule: list[tuple[date, Money]]) -> PaymentPlan:
        """Store a plan whose instalments were decided by the caller."""
        self.require_schedule(schedule, assessment=assessment_id)
        existing = self.find_for_assessment(assessment_id)
        if existing is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this assessment already has a payment plan",
                details={"assessment": assessment_id, "plan": existing.id},
            )
        plan_id = self.session.ids.new(EntityPrefix.PLAN)
        self.session.execute(
            "INSERT INTO payment_plans (id, assessment_id, created_at) VALUES (?, ?, ?)",
            (plan_id, assessment_id, format_instant(self.session.clock.now())),
        )
        for sequence, (due_on, amount) in enumerate(schedule, start=1):
            self.session.execute(
                """
                INSERT INTO plan_instalments (id, plan_id, sequence, due_on, amount_cents, paid_cents)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    self.session.ids.new(EntityPrefix.INSTALMENT),
                    plan_id,
                    sequence,
                    due_on.isoformat(),
                    amount.cents,
                ),
            )
        self.session.record(
            "payment_plan",
            plan_id,
            "create",
            {"assessment": assessment_id, "instalments": len(schedule)},
        )
        return self.get(plan_id)

    def replace(self, plan_id: str, schedule: list[tuple[date, Money]], *, reason: str) -> PaymentPlan:
        """Put a new schedule on the same plan row, after calling the old one off.

        The table holds one plan per assessment, so a renegotiation is the same agreement
        rewritten rather than a second one opened: the old instalments go, the new ones arrive, and
        the cancellation is recorded on the trail before it is cleared from the row. What was paid
        stays on the trail and in the payments, so nothing is refunded by renegotiating.
        """
        self.require_schedule(schedule, plan=plan_id)
        self.cancel(plan_id, reason=reason)
        now = format_instant(self.session.clock.now())
        # What was paid is history and stays: only the parts nobody paid are rescheduled, so the
        # record of the agreement shows which instalments were met before it was rewritten.
        kept = [instalment for instalment in self._instalments(plan_id) if instalment.is_paid]
        self.session.execute(
            "DELETE FROM plan_instalments WHERE plan_id = ? AND paid_cents < amount_cents", (plan_id,)
        )
        for sequence, instalment in enumerate(kept, start=1):
            self.session.execute(
                "UPDATE plan_instalments SET sequence = ? WHERE id = ?",
                (sequence, instalment.id),
            )
        self.session.execute(
            "UPDATE payment_plans SET cancelled_at = NULL, cancel_reason = NULL, created_at = ? WHERE id = ?",
            (now, plan_id),
        )
        for sequence, (due_on, amount) in enumerate(schedule, start=len(kept) + 1):
            self.session.execute(
                """
                INSERT INTO plan_instalments (id, plan_id, sequence, due_on, amount_cents, paid_cents)
                VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    self.session.ids.new(EntityPrefix.INSTALMENT),
                    plan_id,
                    sequence,
                    due_on.isoformat(),
                    amount.cents,
                ),
            )
        self.session.record(
            "payment_plan",
            plan_id,
            "replace",
            {"instalments": len(schedule), "kept_paid": len(kept), "reason": reason},
        )
        return self.get(plan_id)

    def get(self, plan_id: str) -> PaymentPlan:
        row = self.session.query_one(f"SELECT {_PLAN_COLUMNS} FROM payment_plans WHERE id = ?", (plan_id,))
        if row is None:
            raise DutyloomError(ErrorCode.NOT_FOUND, "no payment plan with that id", details={"id": plan_id})
        return PaymentPlan.from_row(row, self._instalments(plan_id))

    def find_for_assessment(self, assessment_id: str) -> PaymentPlan | None:
        row = self.session.query_one(
            f"SELECT {_PLAN_COLUMNS} FROM payment_plans WHERE assessment_id = ?",
            (assessment_id,),
        )
        if row is None:
            return None
        plan_id = text_of(row, "id")
        return PaymentPlan.from_row(row, self._instalments(plan_id))

    def for_trader(self, trader_id: str) -> list[PaymentPlan]:
        """Every plan on a trader's charges, newest first."""
        rows = self.session.query(
            f"""
            SELECT {_PLAN_COLUMNS} FROM payment_plans
             WHERE assessment_id IN (
                   SELECT a.id FROM assessments a
                     JOIN declarations d ON d.id = a.declaration_id
                    WHERE d.trader_id = ?
             )
             ORDER BY created_at DESC
            """,
            (trader_id,),
        )
        return [PaymentPlan.from_row(row, self._instalments(text_of(row, "id"))) for row in rows]

    def all_open(self, trader_id: str | None = None) -> list[PaymentPlan]:
        """Every plan that still has an instalment owing, earliest due first."""
        rows = self.session.query(
            f"SELECT {_PLAN_COLUMNS} FROM payment_plans "
            "WHERE closed_at IS NULL AND cancelled_at IS NULL "
            "AND (? IS NULL OR assessment_id IN (SELECT a.id FROM assessments a "
            "JOIN declarations d ON d.id = a.declaration_id WHERE d.trader_id = ?)) "
            "ORDER BY created_at ASC",
            (trader_id, trader_id),
        )
        plans = [PaymentPlan.from_row(row, self._instalments(text_of(row, "id"))) for row in rows]
        return [plan for plan in plans if not plan.is_settled and not plan.is_cancelled]

    def finished(self, *, limit: int = 50) -> list[PaymentPlan]:
        """Plans that are closed or cancelled, most recently finished first.

        The open list is the working list; this is the record of agreements that ended, which an
        auditor asking why a balance stopped being chased needs to see rather than infer.
        """
        rows = self.session.query(
            f"SELECT {_PLAN_COLUMNS} FROM payment_plans "
            "WHERE closed_at IS NOT NULL OR cancelled_at IS NOT NULL "
            "ORDER BY COALESCE(closed_at, cancelled_at) DESC LIMIT ?",
            (limit,),
        )
        return [PaymentPlan.from_row(row, self._instalments(text_of(row, "id"))) for row in rows]

    def record_instalment_payment(self, instalment_id: str, amount: Money) -> Instalment:
        """Add to what has been paid against one instalment, never beyond its amount."""
        row = self._instalment_row(instalment_id)
        instalment = Instalment.from_row(row)
        instalment.require_take(amount)
        self.session.execute(
            "UPDATE plan_instalments SET paid_cents = paid_cents + ? WHERE id = ?",
            (amount.cents, instalment_id),
        )
        self.session.record(
            "plan_instalment",
            instalment_id,
            "pay",
            {"amount_cents": amount.cents, "sequence": instalment.sequence},
        )
        return self._instalment(instalment_id)

    def move_instalment(self, instalment_id: str, due_on: date, *, reason: str) -> Instalment:
        """Move one unpaid instalment to another date.

        The amount stays where it is: a client asking for time is asking about the date,
        and changing the amount would be a different agreement. A paid instalment cannot
        move - its date is part of what happened, not part of what was agreed.
        """
        instalment = self._instalment(instalment_id)
        if instalment.is_paid:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                "a paid instalment cannot be moved: its date is history",
                details={"instalment": instalment_id},
            )
        plan = self.get(instalment.plan_id)
        if plan.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this plan was cancelled; there is nothing to reschedule",
                details={"plan": plan.id},
            )
        self.session.execute(
            "UPDATE plan_instalments SET due_on = ? WHERE id = ?",
            (due_on.isoformat(), instalment_id),
        )
        self.session.record(
            "payment_plan",
            plan.id,
            "move_instalment",
            {"instalment": instalment_id, "due_on": due_on.isoformat(), "reason": reason},
        )
        return self._instalment(instalment_id)

    def set_instalment_amount(self, instalment_id: str, amount: Money) -> Instalment:
        """Set one instalment's amount, as half of a swap the domain has already agreed."""
        instalment = self._instalment(instalment_id)
        if amount.cents < instalment.paid.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "an instalment cannot be worth less than what was already paid on it",
                details={"instalment": instalment_id, "paid": instalment.paid.format()},
            )
        if amount.cents <= 0:
            raise DutyloomError(ErrorCode.INVALID_MONEY, "an instalment has to be a positive amount")
        self.session.execute(
            "UPDATE plan_instalments SET amount_cents = ? WHERE id = ?",
            (amount.cents, instalment_id),
        )
        return self._instalment(instalment_id)

    def get_instalment(self, instalment_id: str) -> Instalment:
        return self._instalment(instalment_id)

    def record_amend(self, plan_id: str, moved: str, partner: str, delta_cents: int, reason: str) -> None:
        """Put the swap on the audit trail: two amounts changed, and why."""
        self.session.record(
            "payment_plan",
            plan_id,
            "amend_instalment",
            {"instalment": moved, "partner": partner, "delta_cents": delta_cents, "reason": reason},
        )

    def close(self, plan_id: str) -> PaymentPlan:
        """Mark a settled plan closed, so it stops appearing as open."""
        plan = self.get(plan_id)
        if not plan.is_settled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "a plan closes only once every instalment is paid",
                details={"plan": plan_id, "outstanding": plan.outstanding.format()},
            )
        self.session.execute(
            "UPDATE payment_plans SET closed_at = ? WHERE id = ?",
            (format_instant(self.session.clock.now()), plan_id),
        )
        self.session.record("payment_plan", plan_id, "close", {})
        return self.get(plan_id)

    def needing_replacement(self) -> list[tuple[str, str]]:
        """Current charges whose last plan was called off by reassessment."""
        rows = self.session.query(
            """
            SELECT d.number, current.id
              FROM assessments current JOIN declarations d ON d.id = current.declaration_id
             WHERE current.state = 'final' AND current.superseded_by IS NULL AND d.state <> 'void'
               AND (SELECT p.reassessed FROM payment_plans p
                      JOIN assessments a ON a.id = p.assessment_id
                     WHERE a.declaration_id = current.declaration_id
                     ORDER BY a.version DESC LIMIT 1) = 1
            """
        )
        return [(text_of(row, "number"), text_of(row, "id")) for row in rows]

    def cancel(self, plan_id: str, *, reason: str, reassessed: bool = False) -> PaymentPlan:
        """Call the agreement off, keeping what was already paid on the record."""
        plan = self.get(plan_id)
        plan.require_not_cancelled()
        if plan.is_settled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "a settled plan is closed, not cancelled",
                details={"plan": plan_id},
            )
        self.session.execute(
            "UPDATE payment_plans SET cancelled_at = ?, cancel_reason = ?, reassessed = ? WHERE id = ?",
            (format_instant(self.session.clock.now()), reason, int(reassessed), plan_id),
        )
        self.session.record("payment_plan", plan_id, "cancel", {"reason": reason})
        return self.get(plan_id)

    def _instalment_row(self, instalment_id: str) -> Any:
        """The instalment row a caller named by id, or the refusal every reader gives.

        Recording a payment and reading an instalment back both looked the row up and both
        wrote the same refusal; the refusal belongs beside the lookup.
        """
        row = self.session.query_one(
            f"SELECT {_INSTALMENT_COLUMNS} FROM plan_instalments WHERE id = ?",
            (instalment_id,),
        )
        if row is None:
            raise DutyloomError(
                ErrorCode.NOT_FOUND, "no instalment with that id", details={"id": instalment_id}
            )
        return row

    def _instalment(self, instalment_id: str) -> Instalment:
        row = self._instalment_row(instalment_id)
        return Instalment.from_row(row)

    def _instalments(self, plan_id: str) -> tuple[Instalment, ...]:
        rows = self.session.query(
            f"SELECT {_INSTALMENT_COLUMNS} FROM plan_instalments WHERE plan_id = ? ORDER BY sequence ASC",
            (plan_id,),
        )
        return tuple(Instalment.from_row(row) for row in rows)


__all__ = ["PlansRepo"]
