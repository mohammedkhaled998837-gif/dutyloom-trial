"""What one month added to the late interest on each unpaid balance."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.rates import Rate
from dutyloom.reports import interest
from dutyloom.reports.month_close import MonthWindow
from dutyloom.spec.enums import DeclarationState
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _month() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m")


def _clock_month(repos: Repos) -> MonthWindow:
    """The month the store's own clock is in - the one a repos test can reason about."""
    return MonthWindow.parse(repos.session.clock.now().strftime("%Y-%m"))


def _late_by_a_year(repos: Repos) -> None:
    """Put the declaration's lodgement a year back, so a month of interest is real money."""
    declaration = repos.declarations.find_by_number("DECL-1")
    assert declaration is not None
    repos.declarations.update_state(
        declaration.id, DeclarationState.ASSESSED, lodged_at="2025-01-01T00:00:00+00:00"
    )
    repos.settings.set_late_interest(rate=Rate.parse("12%"), grace_days=0)


class TestInterestCommand:
    def test_a_month_with_no_rate_accrues_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "interest", "--month", _month()))
        assert payload["accrued"] == "$0.00"
        assert payload["basis"] == interest.BASIS
        assert payload["month"] == _month()
        assert payload["rows"][0]["declaration"] == "DECL-1"

    @pytest.mark.usefixtures("pinned")
    def test_a_late_balance_accrues_inside_the_month(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        report = interest.build(repos, _clock_month(repos))
        assert report.lines[0].interest_in_month.cents > 0
        assert report.accrued.cents > 0

    def test_a_bad_month_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "interest", "--month", "2026-13").code == 2

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "interest", "--month", _month(), "--trader", "NOPE").code == 2

    @pytest.mark.usefixtures("pinned")
    def test_a_paid_balance_is_not_in_the_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assert declaration is not None
        repos.declarations.update_state(declaration.id, DeclarationState.VOID)
        assert interest.build(repos, _clock_month(repos)).lines == ()


@pytest.mark.usefixtures("pinned")
class TestInterestDecisions:
    def test_a_waived_balance_is_listed_with_nothing_accrued(
        self, lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assessment = repos.assessments.current_for_declaration(declaration.id)  # type: ignore[union-attr]
        assert assessment is not None
        repos.waivers.waive(
            declaration_id=declaration.id,  # type: ignore[union-attr]
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
        )
        report = interest.build(repos, _clock_month(repos))
        assert report.lines[0].waived is True
        assert report.accrued.cents == 0

    def test_ignoring_the_decision_shows_what_it_holds_back(
        self, lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assessment = repos.assessments.current_for_declaration(declaration.id)  # type: ignore[union-attr]
        assert assessment is not None
        repos.waivers.waive(
            declaration_id=declaration.id,  # type: ignore[union-attr]
            assessment_id=assessment.id,
            reason="goodwill",
            actor="tester",
        )
        ignored = interest.build(repos, _clock_month(repos), respect_waiver=False)
        assert ignored.accrued.cents > 0

    def test_a_disputed_balance_accrues_nothing_but_stays_listed(
        self, lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        declaration = repos.declarations.find_by_number("DECL-1")
        assessment = repos.assessments.current_for_declaration(declaration.id)  # type: ignore[union-attr]
        assert assessment is not None
        repos.disputes.open(
            assessment_id=assessment.id,
            trader_id=declaration.trader_id,  # type: ignore[union-attr]
            reason="value disagreed",
            actor="tester",
        )
        report = interest.build(repos, _clock_month(repos))
        assert report.lines[0].disputed is True
        assert report.accrued.cents == 0


class TestMonthWindowPart:
    def test_a_finished_month_ends_on_its_last_day(self) -> None:
        from datetime import date

        start, end = interest.month_days(MonthWindow.parse("2026-02"), date(2026, 12, 28))
        assert start == date(2026, 2, 1)
        assert end == date(2026, 2, 28)

    def test_a_running_month_stops_today(self) -> None:
        from datetime import date

        start, end = interest.month_days(MonthWindow.parse("2026-12"), date(2026, 12, 10))
        assert start == date(2026, 12, 1)
        assert end == date(2026, 12, 10)

    def test_the_customer_view_adds_the_declarations_up(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        payload = _json(cli("report", "interest", "--month", _month(), "--by-customer"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["declarations"] == 1
        assert row["interest_in_month"] == payload["accrued"]

    def test_the_two_views_report_the_same_total(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        _late_by_a_year(repos)
        by_file = _json(cli("report", "interest", "--month", _month()))
        by_trader = _json(cli("report", "interest", "--month", _month(), "--by-customer"))
        assert by_file["accrued"] == by_trader["accrued"]
        assert by_file["to_date"] == by_trader["to_date"]
