"""A payment plan: one assessment split over dated instalments.

Duty is sometimes paid over a period agreed with the authority, and a broker needs
the dates and the amounts on record rather than in a spreadsheet. The plan holds
only what the agreement says; it never moves money itself. A payment applied to an
instalment goes through the ordinary allocation path, so the assessment and the
plan cannot disagree about how much has been paid.

Amounts are integer cents throughout. The split puts the remainder on the last
instalment, so the instalments always add up to the balance exactly - a plan whose
parts do not sum to the whole is a plan that leaves a cent owing forever.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.common import (
    day_of,
    instant_of,
    int_of,
    optional_instant_of,
    optional_text_of,
    text_of,
)


@dataclass(frozen=True)
class Instalment:
    """One dated part of a plan."""

    id: str
    plan_id: str
    sequence: int
    due_on: date
    amount: Money
    paid: Money

    @property
    def outstanding(self) -> Money:
        return Money(max(0, self.amount.cents - self.paid.cents))

    @property
    def is_paid(self) -> bool:
        return self.paid.cents >= self.amount.cents

    def is_overdue(self, today: date) -> bool:
        return not self.is_paid and self.due_on < today

    def require_take(self, amount: Money) -> None:
        """Refuse an instalment payment the instalment cannot carry.

        The service asks before it allocates the money and the store asks before it moves the
        row, so a plan that overpays is refused either way. The rule is one rule and it belongs
        on the instalment that knows what it still owes, not in each caller.
        """
        if amount.cents <= 0:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "an instalment payment must be positive",
                details={"amount": amount.format()},
            )
        if amount.cents > self.outstanding.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the instalment cannot take more than it still owes",
                details={
                    "instalment": self.sequence,
                    "sequence": self.sequence,
                    "outstanding": self.outstanding.format(),
                },
            )

    @classmethod
    def from_row(cls, row: Any) -> Instalment:
        return cls(
            id=text_of(row, "id"),
            plan_id=text_of(row, "plan_id"),
            sequence=int_of(row, "sequence"),
            due_on=day_of(row, "due_on"),
            amount=Money(int_of(row, "amount_cents")),
            paid=Money(int_of(row, "paid_cents")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "due_on": self.due_on.isoformat(),
            "amount": self.amount.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "paid_in_full": self.is_paid,
        }


@dataclass(frozen=True)
class PaymentPlan:
    """A plan and its instalments, in order."""

    id: str
    assessment_id: str
    created_at: datetime
    closed_at: datetime | None
    instalments: tuple[Instalment, ...]
    cancelled_at: datetime | None = None
    cancel_reason: str | None = None

    @property
    def total(self) -> Money:
        running = Money.zero()
        for instalment in self.instalments:
            running = running + instalment.amount
        return running

    @property
    def paid(self) -> Money:
        running = Money.zero()
        for instalment in self.instalments:
            running = running + instalment.paid
        return running

    @property
    def outstanding(self) -> Money:
        return Money(max(0, self.total.cents - self.paid.cents))

    @property
    def is_cancelled(self) -> bool:
        """True once the agreement was called off rather than paid out."""
        return self.cancelled_at is not None

    def require_not_cancelled(self) -> None:
        """Refuse work on a plan that was called off.

        The service that reschedules a plan and the store that cancels it each checked this and
        wrote the same refusal. It belongs on the plan, which knows it was cancelled.
        """
        if self.is_cancelled:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this plan was already cancelled",
                details={"plan": self.id},
            )

    @property
    def is_settled(self) -> bool:
        return all(instalment.is_paid for instalment in self.instalments)

    def overdue(self, today: date) -> tuple[Instalment, ...]:
        return tuple(instalment for instalment in self.instalments if instalment.is_overdue(today))

    def next_due(self) -> Instalment | None:
        """The first instalment that is still owing, paid or overdue."""
        for instalment in self.instalments:
            if not instalment.is_paid:
                return instalment
        return None

    def require_next_due(self) -> Instalment:
        """The next instalment to collect, or the refusal when the plan is paid out.

        `payment plan-pay` without a sequence and the service that pays a plan both needed the
        next instalment and both refused a plan with nothing left in the same words. The refusal
        belongs beside the walk.
        """
        following = self.next_due()
        if following is None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "every instalment on this plan is already paid",
                details={"plan": self.id},
            )
        return following

    def to_dict(self, *, today: date | None = None) -> dict[str, Any]:
        """Render the plan; the caller passes the day it is being read on."""
        if today is None:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a plan needs the day it is being read on",
                details={"plan": self.id},
            )
        moment = today
        return {
            "id": self.id,
            "assessment_id": self.assessment_id,
            "created_at": format_instant(self.created_at),
            "closed_at": format_instant(self.closed_at) if self.closed_at else None,
            "instalments": len(self.instalments),
            "total": self.total.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "settled": self.is_settled,
            "cancelled_at": format_instant(self.cancelled_at) if self.cancelled_at else None,
            "cancel_reason": self.cancel_reason,
            "overdue": len(self.overdue(moment)),
            "rows": [instalment.to_dict() for instalment in self.instalments],
        }

    @classmethod
    def from_row(cls, row: Any, instalments: tuple[Instalment, ...]) -> PaymentPlan:
        return cls(
            id=text_of(row, "id"),
            assessment_id=text_of(row, "assessment_id"),
            created_at=instant_of(row, "created_at"),
            closed_at=optional_instant_of(row, "closed_at"),
            instalments=instalments,
            cancelled_at=optional_instant_of(row, "cancelled_at"),
            cancel_reason=optional_text_of(row, "cancel_reason"),
        )


__all__ = ["Instalment", "PaymentPlan"]
