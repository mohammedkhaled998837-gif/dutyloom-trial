"""A day typed on the command line is checked in one place.

`payment plan-open`, `payment plan-replace` and `quota list` each parsed the date themselves and
each wrote its own sentence, so the same typo read "first-due is not an ISO date" at one door and
"on-day is not an ISO date" at another. They ask `validation.require_day`.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


class TestEveryDoor:
    def test_plan_open_refuses_a_bad_day(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        result = cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "2",
            "--first-due",
            "not-a-date",
        )
        assert result.code == 2

    def test_plan_replace_refuses_one(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan = cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "2",
            "--first-due",
            "2026-04-30",
        )
        plan_id = str(plan.payload["plan"])
        result = cli(
            "payment",
            "plan-replace",
            "--plan",
            plan_id,
            "--instalments",
            "3",
            "--first-due",
            "not-a-date",
            "--reason",
            "renegotiated",
        )
        assert result.code == 2

    def test_quota_list_refuses_one(self, cli: Callable[..., CliResult]) -> None:
        assert cli("quota", "list", "--on-day", "not-a-date").code == 2

    def test_a_good_day_still_passes(self, cli: Callable[..., CliResult]) -> None:
        assert cli("quota", "list", "--on-day", "2026-03-02").code == 0
