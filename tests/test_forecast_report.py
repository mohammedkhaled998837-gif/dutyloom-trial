"""The week-by-week view of money that is already owed."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from dutyloom.clock import UTC
from dutyloom.domain.context import Repos
from dutyloom.domain.plans import PlanService
from dutyloom.reports import forecast
from tests.conftest import CliResult


def _now() -> datetime:
    return datetime.now(tz=UTC)


class TestForecast:
    def test_a_quiet_ledger_forecasts_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], repos: Repos
    ) -> None:
        report = forecast.build(repos, now=_now(), weeks=4)
        assert len(report.weeks) == 4
        assert report.scheduled.cents == 0
        assert report.total.cents == 0

    def test_an_instalment_lands_in_the_week_it_falls_due(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        moment = _now()
        first_due = moment.date() + timedelta(days=3)
        plan = PlanService(repos).open_plan(
            lodged["assessment_id"], count=2, first_due=first_due, interval_days=7
        )
        report = forecast.build(repos, now=moment, weeks=6)
        assert report.scheduled.cents == plan.total.cents
        assert report.undated.cents == 0
        counted = sum(week.count for week in report.weeks)
        assert counted == 2

    def test_duty_with_no_plan_keeps_its_own_undated_line(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        report = forecast.build(repos, now=_now(), weeks=4)
        assert report.scheduled.cents == 0
        assert report.undated_count >= 1
        assert report.undated.cents > 0

    def test_a_dated_instalment_is_never_counted_twice(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], repos: Repos
    ) -> None:
        moment = _now()
        PlanService(repos).open_plan(
            lodged["assessment_id"],
            count=1,
            first_due=moment.date() + timedelta(days=2),
            interval_days=7,
        )
        report = forecast.build(repos, now=moment, weeks=4)
        assert report.undated.cents == 0


class TestForecastCommand:
    def test_the_command_prints_the_buckets(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("report", "forecast", "--weeks", "2")
        assert result.code == 0, result.text
        assert result.payload is not None
        assert len(result.payload["weeks"]) == 2
        assert result.payload["as_of"]

    def test_zero_weeks_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "forecast", "--weeks", "0")
        assert result.code != 0
