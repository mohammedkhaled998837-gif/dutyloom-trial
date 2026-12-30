"""Opening a plan and paying it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pytest

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.plans import MAX_INSTALMENTS, PlanService, split_balance
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from tests.conftest import CliResult


class TestSplit:
    def test_the_parts_add_up_to_the_balance(self) -> None:
        parts = split_balance(Money(10000), 3)
        assert [part.cents for part in parts] == [3333, 3333, 3334]
        assert sum(part.cents for part in parts) == 10000

    def test_one_instalment_is_the_whole_balance(self) -> None:
        assert [part.cents for part in split_balance(Money(999), 1)] == [999]

    def test_a_balance_that_divides_exactly_has_no_remainder(self) -> None:
        assert [part.cents for part in split_balance(Money(900), 3)] == [300, 300, 300]

    @pytest.mark.parametrize("count", [0, MAX_INSTALMENTS + 1])
    def test_an_impossible_count_is_refused(self, count: int) -> None:
        with pytest.raises(DutyloomError) as caught:
            split_balance(Money(10000), count)
        assert caught.value.code is ErrorCode.INVALID_INPUT

    def test_more_instalments_than_cents_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            split_balance(Money(2), 3)

    def test_nothing_to_pay_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            split_balance(Money(0), 1)
        assert caught.value.code is ErrorCode.INVALID_MONEY


class TestOpenPlan:
    def test_a_plan_splits_the_unpaid_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        plan = PlanService(repos).open_plan(
            assessment.id, count=2, first_due=date(2026, 4, 30), interval_days=30
        )
        assert plan.total.cents == assessment.total.cents
        assert plan.instalments[1].due_on == date(2026, 5, 30)

    def test_a_held_declaration_cannot_be_planned(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        # Held through the service on this same connection: the CLI opens its own,
        # and a second writer would wait on the transaction this fixture holds.
        DeclarationService(repos).hold(declaration.id, reason="inspection")
        with pytest.raises(DutyloomError) as caught:
            PlanService(repos).open_plan(assessment.id, count=2, first_due=date(2026, 4, 30))
        assert caught.value.code is ErrorCode.CONFLICT

    def test_a_zero_interval_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        with pytest.raises(DutyloomError):
            PlanService(repos).open_plan(assessment.id, count=2, first_due=date(2026, 4, 30), interval_days=0)


class TestPayInstalment:
    def test_paying_an_instalment_moves_the_assessment_forward(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        service = PlanService(repos)
        plan = service.open_plan(assessment.id, count=2, first_due=date(2026, 4, 30))
        payment = repos.billing.record_payment(
            __import__("dutyloom.store.billing_repo", fromlist=["PaymentDraft"]).PaymentDraft(
                trader_id=declaration.trader_id,
                amount=plan.instalments[0].amount,
                method=__import__("dutyloom.spec.enums", fromlist=["PaymentMethod"]).PaymentMethod.TRANSFER,
                received_at=repos.session.clock.now(),
                reference="INST-1",
            )
        )
        instalment, refreshed = service.pay_instalment(
            plan.id, sequence=1, payment_id=payment.id, amount=plan.instalments[0].amount
        )
        assert instalment.is_paid
        assert refreshed.paid.cents == plan.instalments[0].amount.cents
        assert repos.assessments.allocated_total(assessment.id) == plan.instalments[0].amount.cents

    def test_an_unknown_instalment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        plan = PlanService(repos).open_plan(assessment.id, count=1, first_due=date(2026, 4, 30))
        with pytest.raises(DutyloomError) as caught:
            PlanService(repos).pay_instalment(plan.id, sequence=9, payment_id="pay_nope", amount=Money(1))
        assert caught.value.code is ErrorCode.NOT_FOUND
