"""Storing a payment plan and its instalments."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from tests.conftest import CliResult


def _assessment_id(repos: Repos) -> str:
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    assessment = repos.assessments.current_for_declaration(declaration.id)
    assert assessment is not None
    return assessment.id


class TestPlanStorage:
    def test_a_plan_round_trips_with_its_instalments(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        plan = repos.plans.create(
            _assessment_id(repos),
            [(date(2026, 4, 30), Money(5000)), (date(2026, 5, 31), Money(7000))],
        )
        assert len(plan.instalments) == 2
        assert plan.total.cents == 12000
        assert plan.instalments[0].sequence == 1
        assert plan.instalments[1].due_on == date(2026, 5, 31)

    def test_a_second_plan_for_one_assessment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        assessment_id = _assessment_id(repos)
        repos.plans.create(assessment_id, [(date(2026, 4, 30), Money(1000))])
        with pytest.raises(DutyloomError) as caught:
            repos.plans.create(assessment_id, [(date(2026, 5, 31), Money(1000))])
        assert caught.value.code is ErrorCode.CONFLICT

    def test_a_payment_against_an_instalment_is_capped_at_what_it_owes(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        plan = repos.plans.create(_assessment_id(repos), [(date(2026, 4, 30), Money(1000))])
        first = plan.instalments[0]
        paid = repos.plans.record_instalment_payment(first.id, Money(400))
        assert paid.paid.cents == 400
        assert paid.outstanding.cents == 600
        with pytest.raises(DutyloomError) as caught:
            repos.plans.record_instalment_payment(first.id, Money(601))
        assert caught.value.code is ErrorCode.INVALID_MONEY


class TestCancellation:
    def test_a_plan_can_be_cancelled_with_a_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        plan = repos.plans.create(_assessment_id(repos), [(date(2026, 4, 30), Money(1000))])
        cancelled = repos.plans.cancel(plan.id, reason="renegotiated")
        assert cancelled.is_cancelled
        assert cancelled.cancel_reason == "renegotiated"

    def test_a_cancelled_plan_leaves_the_open_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        plan = repos.plans.create(_assessment_id(repos), [(date(2026, 4, 30), Money(1000))])
        assert len(repos.plans.all_open()) == 1
        repos.plans.cancel(plan.id, reason="renegotiated")
        assert repos.plans.all_open() == []

    def test_cancelling_twice_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        plan = repos.plans.create(_assessment_id(repos), [(date(2026, 4, 30), Money(1000))])
        repos.plans.cancel(plan.id, reason="renegotiated")
        with pytest.raises(DutyloomError) as caught:
            repos.plans.cancel(plan.id, reason="again")
        assert caught.value.code is ErrorCode.CONFLICT

    def test_a_settled_plan_cannot_be_cancelled(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        plan = repos.plans.create(_assessment_id(repos), [(date(2026, 4, 30), Money(1000))])
        repos.plans.record_instalment_payment(plan.instalments[0].id, Money(1000))
        with pytest.raises(DutyloomError) as caught:
            repos.plans.cancel(plan.id, reason="too late")
        assert caught.value.code is ErrorCode.CONFLICT
