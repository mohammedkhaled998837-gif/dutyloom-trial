"""The payable total, and the audit trail's tolerance of its own verbs.

Two defects found by a reading of the code, kept here so they cannot come back:

* an assessment total added the customs value to the duty, so every balance,
  statement and forecast treated the value of the goods as a debt to customs;
* the audit reader refused verbs the repositories write, so `audit list` failed
  from the first hold, reversal or plan payment in the window.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import days_late, interest_for, late_interest_cents
from dutyloom.money import Money
from dutyloom.spec.assessments import AssessmentTotals
from tests.conftest import CliResult


class TestPayableTotal:
    def test_the_total_is_duty_tax_and_fees_not_the_value_of_the_goods(self) -> None:
        totals = AssessmentTotals(
            customs_value=Money(1_000_000),
            duty=Money(88_983),
            tax=Money(0),
            fees=Money(0),
        )
        assert totals.total.cents == 88_983

    def test_the_payload_still_reports_the_value_separately(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("declaration", "show", "--declaration", "DECL-1").payload
        assert payload is not None
        latest = payload["rows"][0]["assessments"][-1]
        assert latest["customs_value"] != latest["total"]
        assert latest["total"] == latest["duty"]

    def test_what_a_trader_owes_is_the_payable_total(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("trader", "duty", "ACME").payload
        assert payload is not None
        assert payload["outstanding_total"] == lodged["total"]


class TestQuotaReturns:
    def _lodged_with_quota(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> str:
        assert (
            cli(
                "quota",
                "open",
                "--heading",
                "8471.30",
                "--limit",
                "5",
                "--rate",
                "2%",
                "--from",
                "2026-01-01",
                "--to",
                "2026-12-31",
            ).code
            == 0
        )
        cli("declaration", "create", "--number", "D-Q", "--shipment", "SHP-1", "--currency", "EUR")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-Q",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "2",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        lodged = cli("declaration", "lodge", "--declaration", "D-Q")
        assert lodged.code == 0, lodged.text
        return "D-Q"

    def _remaining(self, cli: Callable[..., CliResult]) -> str:
        rows = cli("quota", "list").rows()
        return str(rows[0]["remaining_quantity"])

    def test_amending_and_relodging_does_not_eat_quota_twice(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        number = self._lodged_with_quota(cli, seeded)
        after_first = self._remaining(cli)

        assert cli("declaration", "amend", "--declaration", number, "--reason", "value corrected").code == 0
        assert cli("declaration", "lodge", "--declaration", number).code == 0

        assert self._remaining(cli) == after_first

    def test_voiding_gives_the_quota_back(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        number = self._lodged_with_quota(cli, seeded)
        assert cli("declaration", "void", "--declaration", number, "--reason", "duplicate").code == 0
        assert self._remaining(cli) == "5"


class TestVoidedRowsInRevenue:
    def test_a_voided_declaration_leaves_the_revenue_month(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        before = cli("report", "revenue").rows()[0]["duty"]
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate").code == 0
        after = cli("report", "revenue").rows()
        assert after == [] or after[0]["duty"] != before

    def test_a_voided_declaration_leaves_the_heading_totals(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "duplicate").code == 0
        payload = cli("report", "duty-by-heading").payload
        assert payload is not None
        assert payload["rows"] == []


class TestAuditVerbs:
    def test_a_hold_does_not_break_the_audit_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "hold", "--declaration", "DECL-1", "--reason", "inspection").code == 0
        listed = cli("audit", "list", "--entity", "declaration")
        assert listed.code == 0, listed.text
        assert any(row["action"] == "hold" for row in listed.rows())

    def test_a_reversal_does_not_break_the_audit_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
        )
        assert payment.code == 0, payment.text
        assert payment.payload is not None
        payment_id = str(payment.payload["payment"]["id"])
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque returned").code == 0
        listed = cli("audit", "list", "--entity", "payment")
        assert listed.code == 0, listed.text
        assert any(row["action"] == "reverse" for row in listed.rows())

    def test_a_refund_claim_does_not_break_the_audit_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "transfer",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
        )
        assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "value corrected").code == 0
        assert cli("declaration", "set-costs", "--declaration", "DECL-1", "--freight", "10").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        assert cli("declaration", "assess", "--declaration", "DECL-1").code == 0
        opened = cli(
            "payment",
            "refund-open",
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "5.00",
            "--reason",
            "value corrected downward",
        )
        assert opened.code == 0, opened.text
        listed = cli("audit", "list")
        assert listed.code == 0, listed.text
        assert any(row["action"] == "open" for row in listed.rows())


def _rows(result: object) -> list[dict[str, object]]:
    payload = result.payload  # type: ignore[attr-defined]
    assert payload is not None
    return list(payload["rows"])


class TestLateInterestArithmetic:
    """Simple interest on the amount still owed, in whole cents."""

    def test_no_rate_means_no_interest(self) -> None:
        assert late_interest_cents(100_000, rate_bp=0, days_late=30) == 0

    def test_no_days_late_means_no_interest(self) -> None:
        assert late_interest_cents(100_000, rate_bp=1_200, days_late=0) == 0

    def test_nothing_outstanding_means_no_interest(self) -> None:
        assert late_interest_cents(0, rate_bp=1_200, days_late=90) == 0

    def test_a_year_at_twelve_percent_is_twelve_percent(self) -> None:
        assert late_interest_cents(100_000, rate_bp=1_200, days_late=365) == 12_000

    def test_the_interest_is_rounded_down(self) -> None:
        # 1000 cents at 10% for one day is 0.27 cents, which rounds to nothing.
        assert late_interest_cents(1_000, rate_bp=1_000, days_late=1) == 0

    def test_it_does_not_compound(self) -> None:
        first = late_interest_cents(50_000, rate_bp=1_200, days_late=100)
        second = late_interest_cents(50_000, rate_bp=1_200, days_late=100)
        assert first == second

    def test_the_grace_period_is_used_up_first(self) -> None:
        from datetime import date

        assert days_late(due_on=date(2026, 1, 1), today=date(2026, 1, 10), grace_days=14) == 0

    def test_the_days_after_the_grace_period_count(self) -> None:
        from datetime import date

        assert days_late(due_on=date(2026, 1, 1), today=date(2026, 1, 20), grace_days=14) == 5


class TestLateInterestThroughTheCli:
    def test_the_rate_and_grace_are_settings(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%", "--grace-days", "7").code == 0
        shown = cli("config", "show").payload
        assert shown is not None
        assert shown["late_interest_rate"] == "12%"
        assert shown["late_grace_days"] == 7

    def test_a_negative_grace_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("config", "set-late-interest", "--rate", "5%", "--grace-days", "-1").code == 2

    def test_aging_reports_interest_once_a_rate_is_set(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        payload = cli("report", "aging").payload
        assert payload is not None
        assert "total_interest" in payload
        assert payload["rows"][0]["interest"] != ""

    def test_no_rate_reports_no_interest(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = cli("report", "aging").payload
        assert payload is not None
        assert payload["total_interest"] == "$0.00"


class TestInterestEverywhereItIsShown:
    def test_a_declaration_shows_its_interest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        shown = cli("declaration", "show", "--declaration", "DECL-1").payload
        assert shown is not None
        assert shown["rows"][0]["interest"].startswith("$")

    def test_with_no_rate_the_declaration_shows_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        shown = cli("declaration", "show", "--declaration", "DECL-1").payload
        assert shown is not None
        assert shown["rows"][0]["interest"] == "$0.00"

    def test_exposure_carries_the_same_figure_per_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        payload = cli("report", "exposure").payload
        assert payload is not None
        assert "total_interest" in payload
        assert payload["rows"][0]["interest"].startswith("$")

    def test_the_reports_agree_on_the_total(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        aging = cli("report", "aging").payload
        exposure = cli("report", "exposure").payload
        assert aging is not None
        assert exposure is not None
        assert aging["total_interest"] == exposure["total_interest"]

    def test_the_statement_carries_interest_beside_the_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        payload = cli("report", "statement", "--trader", "ACME").payload
        assert payload is not None
        assert "interest" in payload
        assert payload["interest"].startswith("$")

    def test_the_statement_does_not_invent_an_interest_line(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        payload = cli("report", "statement", "--trader", "ACME").payload
        assert payload is not None
        kinds = {row["kind"] for row in payload["rows"]}
        assert "interest" not in kinds

    def test_exceptions_lists_interest_on_a_balance_that_has_been_late(
        self, lodged: dict[str, str], repos: Repos
    ) -> None:
        from dutyloom.rates import Rate
        from dutyloom.reports import exceptions
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id,
            DeclarationState.ASSESSED,
            lodged_at="2025-01-01T00:00:00+00:00",
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        report = exceptions.build(repos)
        assert any(item.kind == "interest_due" for item in report.items)

    def test_a_high_floor_hides_a_small_interest_row(self, lodged: dict[str, str], repos: Repos) -> None:
        from dutyloom.money import Money
        from dutyloom.rates import Rate
        from dutyloom.reports import exceptions
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id,
            DeclarationState.ASSESSED,
            lodged_at="2025-01-01T00:00:00+00:00",
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        report = exceptions.build(repos, min_interest=Money(10_000_000))
        assert not any(item.kind == "interest_due" for item in report.items)

    def test_a_high_floor_hides_the_pennies(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        payload = cli("report", "exceptions", "--min-interest", "1000000").payload
        assert payload is not None
        assert not any(row["kind"] == "interest_due" for row in payload["rows"])

    def test_without_a_rate_there_is_no_interest_exception(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = cli("report", "exceptions").payload
        assert payload is not None
        assert not any(row["kind"] == "interest_due" for row in payload["rows"])

    def test_exposure_counts_the_waived_balances(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        payload = cli("report", "exposure").payload
        assert payload is not None
        assert payload["rows"][0]["waived"] == 1
        assert payload["total_interest"] == "$0.00"

    def test_the_statement_counts_the_waived_balances(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        payload = cli("report", "statement", "--trader", "ACME").payload
        assert payload is not None
        assert payload["waived"] == 1
        assert payload["interest"] == "$0.00"

    def test_a_waived_balance_is_not_an_exception(self, lodged: dict[str, str], repos: Repos) -> None:
        from dutyloom.rates import Rate
        from dutyloom.reports import exceptions
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        assert any(item.kind == "interest_due" for item in exceptions.build(repos).items)
        repos.waivers.waive(
            declaration_id=declaration.id,
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
        )
        assert not any(item.kind == "interest_due" for item in exceptions.build(repos).items)

    def test_aging_marks_the_waived_row(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        payload = cli("report", "aging").payload
        assert payload is not None
        assert payload["waived"] == 1
        assert payload["rows"][0]["waived"] is True

    def test_a_disputed_charge_runs_up_no_interest(self, lodged: dict[str, str], repos: Repos) -> None:
        from dutyloom.rates import Rate
        from dutyloom.reports import aging
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        assert aging.build(repos).total_interest.cents > 0
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        repos.disputes.open(
            assessment_id=assessment.id,
            trader_id=declaration.trader_id,
            reason="value disagreed",
            actor="tester",
        )
        report = aging.build(repos)
        assert report.total_interest.cents == 0
        assert report.disputed == 1
        assert report.rows[0].disputed is True

    def test_aging_can_show_only_the_waived_rows(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert (
            cli("declaration", "waive-interest", "--declaration", "DECL-1", "--reason", "goodwill").code == 0
        )
        only = cli("report", "aging", "--waived-only").payload
        assert only is not None
        assert len(only["rows"]) == 1
        disputed_only = cli("report", "aging", "--disputed-only").payload
        assert disputed_only is not None
        assert disputed_only["rows"] == []

    def test_exposure_can_hide_the_traders_below_the_interest_floor(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        assert cli("report", "exposure").payload["rows"]
        floor = cli("report", "exposure", "--min-interest", "100000").payload
        assert floor is not None
        assert floor["rows"] == []

    def test_plans_can_show_only_the_late_ones(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        from datetime import timedelta

        due = datetime.now(tz=UTC).date() + timedelta(days=10)
        assert (
            cli(
                "payment",
                "plan-open",
                "--assessment",
                lodged["assessment_id"],
                "--instalments",
                "2",
                "--first-due",
                due.isoformat(),
            ).code
            == 0
        )
        assert _rows(cli("report", "plans", "--overdue-only")) == []
        assert len(_rows(cli("report", "plans"))) == 1

    def test_a_waiver_that_ran_out_stops_answering(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        from dutyloom.rates import Rate
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        today = repos.session.clock.now().date()
        repos.waivers.waive(
            declaration_id=declaration.id,
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
            expires_on=today,
        )
        assert repos.waivers.active_for(assessment.id) is not None
        later(1)
        assert repos.waivers.active_for(assessment.id) is None
        assert len(repos.waivers.expired()) == 1
        assert interest_for(repos, assessment, due_on=today).cents > 0

    def test_a_lapsed_waiver_becomes_work(
        self, lodged: dict[str, str], repos: Repos, later: Callable[[int], None]
    ) -> None:
        from dutyloom.rates import Rate
        from dutyloom.reports import actions, exceptions
        from dutyloom.spec.enums import DeclarationState

        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(
            declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
        )
        repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        repos.waivers.waive(
            declaration_id=declaration.id,
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
            expires_on=repos.session.clock.now().date(),
        )
        assert not any(item.kind == "waiver_lapsed" for item in exceptions.build(repos).items)
        later(2)
        assert any(item.kind == "waiver_lapsed" for item in exceptions.build(repos).items)
        listed = actions.build(repos, now=repos.session.clock.now())
        assert any(row.kind == "waiver_lapsed" for row in listed.rows)
