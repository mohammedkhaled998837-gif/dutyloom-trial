"""The instalment calendar: what the plans will collect, month by month."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _plan(
    cli: Callable[..., CliResult], lodged: dict[str, str], *, instalments: int = 3, first_due: str
) -> str:
    opened = cli(
        "payment",
        "plan-open",
        "--assessment",
        lodged["assessment_id"],
        "--instalments",
        str(instalments),
        "--first-due",
        first_due,
        "--interval-days",
        "30",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["plan"])


class TestInstalmentCalendar:
    def test_no_plans_reads_empty(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "instalment-calendar"))
        assert payload["rows"] == []
        assert payload["scheduled_total"] == "$0.00"
        assert payload["overdue"] == "$0.00"

    def test_the_months_ahead_carry_the_schedule(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _plan(cli, lodged, instalments=3, first_due="2027-01-15")
        payload = _json(cli("report", "instalment-calendar", "--months", "6"))
        months = [row["month"] for row in payload["rows"]]
        assert months == ["2027-01", "2027-02", "2027-03"]
        assert payload["scheduled_total"] != "$0.00"
        assert payload["outstanding_total"] == payload["scheduled_total"]

    def test_an_instalment_past_the_horizon_is_left_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _plan(cli, lodged, instalments=3, first_due="2027-01-15")
        payload = _json(cli("report", "instalment-calendar", "--months", "1"))
        assert [row["month"] for row in payload["rows"]] == ["2027-01"]

    def test_what_is_already_late_is_reported_apart(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _plan(cli, lodged, instalments=2, first_due="2026-01-05")
        payload = _json(cli("report", "instalment-calendar"))
        assert payload["overdue_instalments"] == 2
        assert payload["overdue"] != "$0.00"
        assert payload["rows"] == []

    def test_a_paid_instalment_is_not_scheduled_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged, instalments=1, first_due="2027-02-10")
        shown = _json(cli("payment", "plan-show", "--plan", plan_id))["rows"][0]
        amount = str(shown["rows"][0]["amount"]).lstrip("$")
        from datetime import datetime

        from dutyloom.clock import UTC

        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            amount,
            "--method",
            "transfer",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
            "--no-allocate",
        )
        assert paid.code == 0, paid.text
        applied = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--next",
            "--payment",
            str(paid.payload["payment"]["id"]),
            "--amount",
            amount,
        )
        assert applied.code == 0, applied.text
        payload = _json(cli("report", "instalment-calendar"))
        assert payload["rows"] == []

    def test_a_zero_month_window_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "instalment-calendar", "--months", "0").code == 2
