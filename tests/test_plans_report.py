"""Payment plans: what is still owed, and which instalments are late."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from dutyloom.money import Money
from dutyloom.reports import plans
from tests.conftest import CliResult

NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _plan(
    cli: Callable[..., CliResult], lodged: dict[str, str], *, first_due: datetime, parts: int = 2
) -> str:
    opened = cli(
        "payment",
        "plan-open",
        "--assessment",
        lodged["assessment_id"],
        "--instalments",
        str(parts),
        "--first-due",
        first_due.isoformat(),
        "--interval-days",
        "30",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["plan"])


class TestPlansCommand:
    def test_no_plans_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "plans"))
        assert payload["plans"] == 0
        assert payload["outstanding"] == "$0.00"
        assert payload["overdue_plans"] == 0
        assert payload["overdue_amount"] == "$0.00"
        assert payload["rows"] == []

    def test_a_future_plan_owes_money_and_is_not_late(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        due = datetime.now(tz=UTC).date() + timedelta(days=30)
        plan = _plan(cli, lodged, first_due=due)
        payload = _json(cli("report", "plans"))
        row = payload["rows"][0]
        assert row["plan"] == plan
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["instalments"] == 2
        assert row["overdue_count"] == 0
        assert row["days_overdue"] == 0
        assert row["next_due"] == due.isoformat()
        assert payload["plans"] == 1
        assert payload["outstanding"] == lodged["total"]
        assert payload["overdue_plans"] == 0

    def test_a_past_first_instalment_is_late(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        due = datetime.now(tz=UTC).date() - timedelta(days=10)
        _plan(cli, lodged, first_due=due)
        payload = _json(cli("report", "plans"))
        row = payload["rows"][0]
        assert row["overdue_count"] == 1
        assert row["days_overdue"] == 10
        assert row["overdue_amount"] != "$0.00"
        assert payload["overdue_plans"] == 1
        assert payload["overdue_amount"] == row["overdue_amount"]

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "plans", "--trader", "NOPE").code == 2

    def test_a_late_instalment_carries_interest_once_a_rate_is_set(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "24%").code == 0
        _plan(cli, lodged, first_due=datetime.now(tz=UTC).date() - timedelta(days=100))
        payload = _json(cli("report", "plans"))
        assert payload["interest"] != "$0.00"
        assert payload["rows"][0]["interest"] == payload["interest"]

    def test_a_plan_inside_its_dates_carries_no_interest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "24%").code == 0
        _plan(cli, lodged, first_due=datetime.now(tz=UTC).date() + timedelta(days=5))
        payload = _json(cli("report", "plans"))
        assert payload["interest"] == "$0.00"
        assert payload["rows"][0]["interest"] == "$0.00"


def _line(
    trader: str = "ACME",
    outstanding: int = 1_000,
    overdue_count: int = 0,
    overdue_amount: int = 0,
    days_overdue: int = 0,
) -> plans.PlanLine:
    return plans.PlanLine(
        plan=f"PLN-{trader}-{days_overdue}",
        declaration="DECL-1",
        trader=trader,
        total=Money(2_000),
        paid=Money(2_000 - outstanding),
        outstanding=Money(outstanding),
        instalments=2,
        overdue_count=overdue_count,
        overdue_amount=Money(overdue_amount),
        days_overdue=days_overdue,
        next_due=None,
    )


class TestByTraderFold:
    def test_one_row_per_trader(self) -> None:
        report = plans.PlanReport(lines=(_line(), _line(), _line("BETA")), as_of=NOW)
        assert {row.trader for row in report.by_trader} == {"ACME", "BETA"}

    def test_the_money_adds_up_per_trader(self) -> None:
        report = plans.PlanReport(lines=(_line(outstanding=1_000), _line(outstanding=500)), as_of=NOW)
        assert report.by_trader[0].outstanding.cents == 1_500

    def test_the_worst_lateness_leads(self) -> None:
        lines = (_line("ACME", days_overdue=3), _line("BETA", days_overdue=40))
        report = plans.PlanReport(lines=lines, as_of=NOW)
        assert report.by_trader[0].trader == "BETA"

    def test_overdue_plans_are_counted_apart(self) -> None:
        report = plans.PlanReport(lines=(_line(overdue_count=1, overdue_amount=100), _line()), as_of=NOW)
        row = report.by_trader[0]
        assert row.plans == 2
        assert row.overdue_plans == 1
        assert row.overdue_amount.cents == 100

    def test_no_plans_folds_to_nothing(self) -> None:
        assert plans.PlanReport(lines=(), as_of=NOW).by_trader == ()


class TestPlansByTraderCommand:
    def test_an_open_plan_appears_per_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        due = (datetime.now(tz=UTC) - timedelta(days=40)).date()
        _plan(cli, lodged, first_due=due)
        payload = _json(cli("report", "plans-by-trader"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["plans"] == 1
        assert row["worst_days"] >= 0

    def test_no_plans_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "plans-by-trader"))
        assert payload["rows"] == []
        assert payload["outstanding"] == "$0.00"

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "plans-by-trader", "--trader", "NOPE").code == 2
