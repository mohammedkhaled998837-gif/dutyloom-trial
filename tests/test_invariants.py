"""The accounting identities: they hold on a good ledger and catch a broken one."""

from __future__ import annotations

from collections.abc import Callable

from dutyloom.domain.context import Repos
from dutyloom.ledger import invariants
from dutyloom.money import Money
from dutyloom.spec.enums import PaymentMethod, TraderKind
from dutyloom.spec.traders import TraderDraft
from dutyloom.store.billing_repo import PaymentDraft
from tests.conftest import CliResult


def _pay_and_allocate(repos: Repos, amount: Money, assessment_id: str) -> None:
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    payment = repos.billing.record_payment(
        PaymentDraft(
            trader_id=declaration.trader_id,
            amount=amount,
            method=PaymentMethod.TRANSFER,
            received_at=repos.session.clock.now(),
            reference="INV-1",
        )
    )
    repos.billing.allocate(payment.id, assessment_id, amount)


class TestOnAGoodLedger:
    def test_an_empty_database_holds_every_identity(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        report = invariants.check(repos.session)
        assert report.holds
        assert len(report.checks) == 10

    def test_a_paid_assessment_holds_every_identity(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        total = repos.assessments.get(lodged["assessment_id"]).total
        _pay_and_allocate(repos, total, lodged["assessment_id"])
        assert invariants.check(repos.session).holds


class TestOnABrokenLedger:
    def test_a_total_that_does_not_match_its_parts_is_caught(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        repos.session.execute(
            "UPDATE assessments SET total_cents = total_cents + 1 WHERE id = ?",
            (lodged["assessment_id"],),
        )
        report = invariants.check(repos.session)
        assert not report.holds
        assert {item.check for item in report.violations} == {"assessment_total_matches_parts"}

    def test_an_allocation_larger_than_its_payment_is_caught(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        payment = repos.billing.record_payment(
            PaymentDraft(
                trader_id=declaration.trader_id,
                amount=Money(1_000),
                method=PaymentMethod.TRANSFER,
                received_at=repos.session.clock.now(),
                reference="INV-2",
            )
        )
        repos.session.execute(
            "INSERT INTO payment_allocations (id, payment_id, assessment_id, amount_cents, created_at) "
            "VALUES ('pal_broken', ?, ?, 5000, '2026-03-02T09:30:00+00:00')",
            (payment.id, lodged["assessment_id"]),
        )
        checks = {item.check for item in invariants.check(repos.session).violations}
        assert "allocation_within_payment" in checks

    def test_an_allocation_on_a_voided_charge_is_caught(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        payment = repos.billing.record_payment(
            PaymentDraft(
                trader_id=declaration.trader_id,
                amount=Money(1_000),
                method=PaymentMethod.TRANSFER,
                received_at=repos.session.clock.now(),
                reference="INV-3",
            )
        )
        repos.billing.allocate(payment.id, lodged["assessment_id"], Money(1_000))
        repos.session.execute(
            "UPDATE assessments SET state = 'void' WHERE id = ?", (lodged["assessment_id"],)
        )
        checks = {item.check for item in invariants.check(repos.session).violations}
        assert "no_allocation_on_a_voided_charge" in checks

    def test_a_reversed_payment_holding_an_allocation_is_caught(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        payment = repos.billing.record_payment(
            PaymentDraft(
                trader_id=declaration.trader_id,
                amount=Money(1_000),
                method=PaymentMethod.TRANSFER,
                received_at=repos.session.clock.now(),
                reference="INV-4",
            )
        )
        repos.billing.allocate(payment.id, lodged["assessment_id"], Money(1_000))
        repos.session.execute(
            "UPDATE payments SET reversed_at = '2026-03-02T10:00:00+00:00' WHERE id = ?", (payment.id,)
        )
        checks = {item.check for item in invariants.check(repos.session).violations}
        assert "no_reversed_payment_still_allocated" in checks


class TestTheCommand:
    def test_a_clean_ledger_reports_that_it_holds(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli("data", "invariants")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["holds"] is True
        assert result.payload["count"] == 0

    def test_health_carries_the_same_verdict(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("data", "health").payload
        assert payload is not None
        checks = {row["check"]: row for row in payload["rows"]}
        assert checks["ledger"]["severity"] == "ok"


class TestTheStatementIdentity:
    def test_a_payment_keeps_the_statement_and_aging_together(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        total = repos.assessments.get(lodged["assessment_id"]).total
        _pay_and_allocate(repos, Money(total.cents // 2), lodged["assessment_id"])
        assert invariants.check(repos.session).holds

    def test_a_refund_booked_to_the_wrong_trader_is_caught(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        total = repos.assessments.get(lodged["assessment_id"]).total
        _pay_and_allocate(repos, total, lodged["assessment_id"])
        # Written on the fixture connection: a CLI call here would open a second
        # writer on the same database and wait on this transaction.
        other = repos.traders.create(TraderDraft(code="OTHER", name="Other Ltd", kind=TraderKind.IMPORTER))

        # A refund that reduces one trader's charge while the statement shows it
        # leaving another trader's account: two reports, two answers, one ledger.
        repos.session.execute(
            "INSERT INTO refund_claims (id, assessment_id, trader_id, amount_cents, reason, "
            "state, reference, opened_at, paid_at) VALUES "
            "('rfc_wrong', ?, ?, 1000, 'corrupt', 'paid', 'R-1', "
            "'2026-03-02T09:30:00+00:00', '2026-03-02T09:30:00+00:00')",
            (lodged["assessment_id"], other.id),
        )
        checks = {item.check for item in invariants.check(repos.session).violations}
        assert "statement_agrees_with_aging" in checks
