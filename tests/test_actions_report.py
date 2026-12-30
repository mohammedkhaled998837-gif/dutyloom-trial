"""The single list of things waiting on a person."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.domain.plans import PlanService
from dutyloom.money import Money
from dutyloom.reports import actions
from tests.conftest import CliResult


def _report(repos: Repos) -> actions.ActionList:
    """Build the list as of now.

    The CLI writes with the system clock and the store fixture has a pinned one, so
    a list built from the fixture clock would judge rows written months later.
    """
    return actions.build(repos, now=datetime.now(tz=UTC))


class TestActionList:
    def test_only_a_lapsing_licence_blocks_a_fresh_ledger(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        # The seeded licence ends 2026-12-31, and the fixture runs near that date.
        kinds = {row.kind for row in _report(repos).blocking}
        assert kinds <= {"licence_expiring"}

    def test_an_old_lodged_declaration_becomes_routine_work(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        later = datetime.now(tz=UTC) + timedelta(days=30)
        kinds = {row.kind for row in actions.build(repos, now=later).rows}
        assert any(kind.startswith("declaration_") for kind in kinds)

    def test_a_licence_ending_soon_blocks(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        moment = datetime.now(tz=UTC).replace(year=2026, month=12, day=10)
        kinds = {row.kind for row in actions.build(repos, now=moment).blocking}
        assert "licence_expiring" in kinds

    def test_the_order_puts_blocking_items_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        moment = datetime.now(tz=UTC).replace(year=2026, month=12, day=10)
        report = actions.build(repos, now=moment)
        priorities = [row.priority.rank for row in report.rows]
        assert priorities == sorted(priorities)

    def test_every_row_says_what_it_is_and_why(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        for row in _report(repos).rows:
            assert row.kind
            assert row.reference
            assert row.detail

    def test_the_report_renders_to_plain_data(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        payload = _report(repos).to_dict()
        assert payload["count"] >= 1
        assert "priority" in payload["rows"][0]

    def test_an_overdue_instalment_is_blocking(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        assessment = repos.assessments.current_for_declaration(declaration.id)
        assert assessment is not None
        PlanService(repos).open_plan(assessment.id, count=2, first_due=date(2020, 1, 1), interval_days=30)
        kinds = {row.kind for row in _report(repos).blocking}
        assert "instalment_overdue" in kinds

    def test_a_bond_ending_soon_blocks(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        # Written on the fixture connection: a CLI call here would open a second
        # writer on the same database and block until the store lock times out.
        trader = repos.traders.find_by_code("ACME")
        assert trader is not None
        repos.billing.create_bond(
            trader.id,
            "B-SOON",
            "surety",
            Money(100_000),
            datetime.now(tz=UTC) + timedelta(days=10),
        )
        kinds = {row.kind for row in _report(repos).blocking}
        assert "bond_expiring" in kinds


class TestStaleCredit:
    def _hold(self, cli: Callable[..., CliResult], received_at: str) -> None:
        assert (
            cli(
                "payment",
                "record",
                "--trader",
                "ACME",
                "--amount",
                "40.00",
                "--method",
                "transfer",
                "--received-at",
                received_at,
                "--no-allocate",
            ).code
            == 0
        )

    def _kinds(self, cli: Callable[..., CliResult]) -> list[str]:
        payload = cli("report", "actions").payload
        assert payload is not None
        return [row["kind"] for row in payload["rows"]]

    def test_money_held_for_a_few_days_is_not_an_action(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._hold(cli, "2026-12-20T10:00:00+00:00")
        assert "credit_held_too_long" not in self._kinds(cli)

    def test_money_held_past_the_warning_is_an_action(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._hold(cli, "2026-01-05T10:00:00+00:00")
        assert "credit_held_too_long" in self._kinds(cli)

    def test_a_returned_credit_is_no_longer_an_action(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        self._hold(cli, "2026-01-05T10:00:00+00:00")
        assert (
            cli(
                "payment",
                "credit-refund",
                "--trader",
                "ACME",
                "--amount",
                "40.00",
                "--reason",
                "returned",
                "--received-at",
                "2026-12-28T10:00:00+00:00",
            ).code
            == 0
        )
        assert "credit_held_too_long" not in self._kinds(cli)
