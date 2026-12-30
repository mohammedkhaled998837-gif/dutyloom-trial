"""The month's cash view: in, out, and what stayed."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.domain.refunds import RefundService
from dutyloom.money import Money
from dutyloom.reports import cash
from dutyloom.reports.month_close import MonthWindow
from dutyloom.spec.enums import PaymentMethod
from dutyloom.store.billing_repo import PaymentDraft
from tests.conftest import CliResult


def _assessment(repos: Repos) -> str:
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    assessment = repos.assessments.current_for_declaration(declaration.id)
    assert assessment is not None
    return assessment.id


def _pay(repos: Repos, cents: int, *, reference: str) -> str:
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    payment = repos.billing.record_payment(
        PaymentDraft(
            trader_id=declaration.trader_id,
            amount=Money(cents),
            method=PaymentMethod.TRANSFER,
            received_at=datetime.now(tz=UTC),
            reference=reference,
        )
    )
    return payment.id


class TestCashReport:
    def _window(self, repos: Repos) -> MonthWindow:
        """The month the CLI's own clock is in, which is where the fixtures land.

        The store fixture has a pinned clock; the CLI does not, so a window built
        from the fixture clock would look at a month nothing was written in.
        """
        return cash.current_window(datetime.now(tz=UTC).date())

    def _fixture_window(self, repos: Repos) -> MonthWindow:
        """The month the store fixture's clock is in, where service writes land."""
        return cash.current_window(repos.session.clock.now().date())

    def test_an_empty_month_moves_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        report = cash.build(repos, self._window(repos))
        assert report.received.count == 0
        assert report.net.cents == 0
        assert report.balanced

    def test_a_payment_is_money_in(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _pay(repos, 25000, reference="IN-1")
        report = cash.build(repos, self._window(repos))
        assert report.received.count == 1
        assert report.net.cents == 25000

    def test_a_reversal_comes_in_and_then_goes_back_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        """The month that took the money and gave it back has a net of nothing.

        The receipt used to be dropped from received and subtracted again in returned, so a
        payment that bounced inside its own month read as money the desk had lost (defect 14).
        Collections already told the other story - received 30, reversed 10, net 20 - and the two
        reports are read side by side.
        """
        payment_id = _pay(repos, 25000, reference="IN-2")
        repos.billing.reverse_payment(payment_id, reason="bounced", at=datetime.now(tz=UTC))
        report = cash.build(repos, self._window(repos))
        assert report.received.count == 1
        assert report.received.total.cents == 25000
        assert report.returned.count == 1
        assert report.net.cents == 0
        assert not report.balanced

    def test_a_refund_is_its_own_line(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        assessment_id = _assessment(repos)
        assessment = repos.assessments.get(assessment_id)
        amount = Money(assessment.total.cents + 5000)
        payment_id = _pay(repos, amount.cents, reference="IN-3")
        repos.billing.allocate(payment_id, assessment_id, amount)
        service = RefundService(repos)
        claim = service.open_claim(assessment_id, amount=Money(5000), reason="amended downward")
        service.submit(claim.id)
        service.approve(claim.id)
        service.pay(claim.id, reference="OUT-1")
        # The refund is stamped by the store clock, so it is read in that month.
        report = cash.build(repos, self._fixture_window(repos))
        assert report.refunded.count == 1
        assert report.refunded.total.cents == 5000
        assert report.net.cents == report.received.total.cents - 5000

    def test_outstanding_is_what_the_month_ends_owing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        report = cash.build(repos, self._window(repos))
        assert report.outstanding.count == 1
        assert report.outstanding.total.cents > 0
