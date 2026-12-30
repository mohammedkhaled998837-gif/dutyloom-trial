"""A cancelled plan is refused on the plan, not in each caller.

The reschedule service and the store's cancel both checked `is_cancelled` and wrote the same
refusal. `PaymentPlan.require_not_cancelled` holds it now.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.plans import Instalment, PaymentPlan
from tests.conftest import CliResult


def _plan(*, cancelled: bool) -> PaymentPlan:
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
                paid=Money(0),
            ),
        ),
        created_at=None,
        closed_at=None,
        cancelled_at="2026-03-10T09:00:00Z" if cancelled else None,
        cancel_reason="trader asked" if cancelled else None,
    )


class TestTheRule:
    def test_a_live_plan_passes(self) -> None:
        _plan(cancelled=False).require_not_cancelled()

    def test_a_cancelled_plan_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            _plan(cancelled=True).require_not_cancelled()
        assert caught.value.code is ErrorCode.CONFLICT
        assert caught.value.details["plan"] == "plan-1"


class TestEveryDoor:
    def test_cancelling_twice_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan = cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "2",
            "--first-due",
            "2026-03-15",
        )
        plan_id = str(plan.payload["plan"])
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "test").code == 0
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "test").code != 0
