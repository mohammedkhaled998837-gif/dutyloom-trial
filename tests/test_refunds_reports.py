"""Refund claims where a broker already looks: the exception list and the month."""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.domain.context import Repos
from dutyloom.domain.refunds import RefundService
from dutyloom.money import Money
from dutyloom.reports import exceptions as exceptions_report
from dutyloom.reports import month_close as month_close_report
from dutyloom.spec.enums import PaymentMethod
from dutyloom.store.billing_repo import PaymentDraft
from tests.conftest import CliResult


def _overpaid_assessment(repos: Repos) -> str:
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
            reference="OVER-2",
        )
    )
    repos.billing.allocate(payment.id, assessment.id, Money(total))
    return assessment.id


class TestRefundsInReports:
    def test_an_open_claim_reaches_the_exception_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        RefundService(repos).open_claim(
            _overpaid_assessment(repos), amount=Money(5000), reason="amended downward"
        )
        # Built on the fixture's own connection: a CLI call would open a second
        # writer and never see a refund this transaction has not committed yet.
        report = exceptions_report.build(repos, now=repos.session.clock.now())
        kinds = {item.kind for item in report.items}
        assert "refund_open" in kinds

    def test_a_paid_claim_leaves_the_exception_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        service = RefundService(repos)
        claim = service.open_claim(_overpaid_assessment(repos), amount=Money(5000), reason="amended downward")
        service.submit(claim.id)
        service.approve(claim.id)
        service.pay(claim.id, reference="BANK-9")
        report = exceptions_report.build(repos, now=repos.session.clock.now())
        kinds = {item.kind for item in report.items}
        assert "refund_open" not in kinds

    def test_the_month_counts_a_refund_that_was_paid(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        service = RefundService(repos)
        claim = service.open_claim(_overpaid_assessment(repos), amount=Money(5000), reason="amended downward")
        service.submit(claim.id)
        service.approve(claim.id)
        service.pay(claim.id, reference="BANK-9")
        month = repos.session.clock.now().strftime("%Y-%m")
        report = month_close_report.build(repos, month_close_report.MonthWindow.parse(month))
        assert report.refunded.count == 1
        assert report.refunded.total.cents == 5000
