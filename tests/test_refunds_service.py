"""Claiming back duty that was overpaid."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.domain.refunds import RefundService, overpaid
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.enums import PaymentMethod, RefundState
from dutyloom.store.billing_repo import PaymentDraft
from tests.conftest import CliResult


def _assessment(repos: Repos) -> str:
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    assessment = repos.assessments.current_for_declaration(declaration.id)
    assert assessment is not None
    return assessment.id


def _overpay(repos: Repos) -> None:
    """Allocate more than the assessment asks, so the ledger holds a credit.

    Done through the repositories on the connection the fixture already holds: a
    CLI call here would open a second writer and wait on that transaction.
    """
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    assessment = repos.assessments.current_for_declaration(declaration.id)
    assert assessment is not None
    total = assessment.total.cents + 5000
    payment = repos.billing.record_payment(
        PaymentDraft(
            trader_id=declaration.trader_id,
            amount=Money(total),
            method=PaymentMethod.TRANSFER,
            received_at=repos.session.clock.now(),
            reference="OVER-1",
        )
    )
    repos.billing.allocate(payment.id, assessment.id, Money(total))


class TestOverpaid:
    def test_an_unpaid_assessment_holds_nothing_extra(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        assert overpaid(repos, _assessment(repos)).cents == 0

    def test_an_overpayment_is_visible(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _overpay(repos)
        assert overpaid(repos, _assessment(repos)).cents == 5000


class TestOpenClaim:
    def test_a_claim_within_the_overpayment_opens(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _overpay(repos)
        claim = RefundService(repos).open_claim(
            _assessment(repos), amount=Money(5000), reason="amended downward"
        )
        assert claim.state is RefundState.OPEN
        assert claim.amount.cents == 5000

    def test_a_claim_larger_than_the_overpayment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _overpay(repos)
        with pytest.raises(DutyloomError) as caught:
            RefundService(repos).open_claim(_assessment(repos), amount=Money(5001), reason="too much")
        assert caught.value.code is ErrorCode.INVALID_MONEY

    def test_claims_cannot_be_stacked_beyond_the_overpayment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _overpay(repos)
        service = RefundService(repos)
        service.open_claim(_assessment(repos), amount=Money(4000), reason="first")
        with pytest.raises(DutyloomError):
            service.open_claim(_assessment(repos), amount=Money(2000), reason="second")

    def test_a_claim_without_a_reason_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _overpay(repos)
        with pytest.raises(DutyloomError) as caught:
            RefundService(repos).open_claim(_assessment(repos), amount=Money(100), reason="  ")
        assert caught.value.code is ErrorCode.INVALID_INPUT


class TestLifecycle:
    def _claim(self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos) -> str:
        _overpay(repos)
        claim = RefundService(repos).open_claim(
            _assessment(repos), amount=Money(5000), reason="amended downward"
        )
        return claim.id

    def test_a_claim_can_be_submitted_and_paid(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        claim_id = self._claim(cli, lodged, repos)
        service = RefundService(repos)
        assert service.submit(claim_id).state is RefundState.SUBMITTED
        assert service.approve(claim_id, note="agreed").state is RefundState.APPROVED
        paid = service.pay(claim_id, reference="BANK-77")
        assert paid.state is RefundState.PAID
        assert paid.reference == "BANK-77"

    def test_paying_before_approval_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        claim_id = self._claim(cli, lodged, repos)
        with pytest.raises(DutyloomError) as caught:
            RefundService(repos).pay(claim_id, reference="BANK-77")
        assert caught.value.code is ErrorCode.INVALID_TRANSITION

    def test_a_rejection_needs_a_reason(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        claim_id = self._claim(cli, lodged, repos)
        with pytest.raises(DutyloomError):
            RefundService(repos).reject(claim_id, note=" ")

    def test_a_rejected_claim_cannot_be_approved(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        claim_id = self._claim(cli, lodged, repos)
        service = RefundService(repos)
        service.reject(claim_id, note="not admissible")
        with pytest.raises(DutyloomError) as caught:
            service.approve(claim_id)
        assert caught.value.code is ErrorCode.INVALID_TRANSITION
