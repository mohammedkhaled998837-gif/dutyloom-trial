"""A plan with nothing left to collect is refused in one place.

`payment plan-pay` without a sequence and the service that pays a plan both walked the
instalments and refused a paid-out plan in the same words. `PaymentPlan.require_next_due` holds
the walk and the refusal.
"""

from __future__ import annotations

from datetime import date

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.plans import Instalment, PaymentPlan


def _plan(*, paid: bool) -> PaymentPlan:
    return PaymentPlan(
        id="plan-1",
        assessment_id="asm-1",
        instalments=(
            Instalment(
                id="inst-1",
                plan_id="plan-1",
                sequence=1,
                due_on=date(2026, 3, 15),
                amount=Money(10000),
                paid=Money(10000 if paid else 0),
            ),
        ),
        created_at=None,
        closed_at=None,
        cancelled_at=None,
        cancel_reason=None,
    )


class TestTheRule:
    def test_a_live_plan_hands_back_the_instalment(self) -> None:
        assert _plan(paid=False).require_next_due().sequence == 1

    def test_a_paid_plan_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            _plan(paid=True).require_next_due()
        assert caught.value.code is ErrorCode.CONFLICT
        assert caught.value.details["plan"] == "plan-1"

    def test_the_sentence_names_the_plan(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            _plan(paid=True).require_next_due()
        assert "already paid" in caught.value.message


class TestTheEmptySchedule:
    """A plan with no instalments is refused by the store that would write it."""

    def test_the_repo_refuses_it(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.plans.require_schedule([], assessment="asm-1")
        assert caught.value.code is ErrorCode.INVALID_INPUT
        assert caught.value.details["assessment"] == "asm-1"

    def test_it_names_the_plan_when_renegotiating(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.plans.require_schedule([], plan="plan-1")
        assert caught.value.details["plan"] == "plan-1"

    def test_a_schedule_passes(self, repos: Repos) -> None:
        repos.plans.require_schedule([(date(2026, 3, 15), Money(100))], assessment="asm-1")
