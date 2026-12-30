"""One interval rule and one "is this plan still live" rule for payment plans.

Opening a plan and replacing one both split a balance over dated instalments, and both wrote the
interval rule out; the cancellation and payout refusals were written in the service and again in
the store.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


def _assessment(cli: Callable[..., CliResult], number: str) -> str:
    shown = _json(cli("declaration", "show", "--declaration", number))
    return str(shown["rows"][0]["assessments"][0]["id"])


def _plan(cli: Callable[..., CliResult], make: Factories, *extra: str) -> CliResult:
    number = make.lodged()
    return cli(
        "payment",
        "plan-open",
        "--assessment",
        _assessment(cli, number),
        "--instalments",
        "3",
        "--first-due",
        "2026-04-01",
        *extra,
    )


class TestTheInterval:
    def test_zero_days_between_instalments_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        assert _plan(cli, make, "--interval-days", "0").code != 0

    def test_a_negative_interval_is_refused(self, cli: Callable[..., CliResult], make: Factories) -> None:
        assert _plan(cli, make, "--interval-days", "-5").code != 0

    def test_one_day_apart_is_allowed(self, cli: Callable[..., CliResult], make: Factories) -> None:
        assert _plan(cli, make, "--interval-days", "1").code == 0

    def test_replacing_a_plan_refuses_the_same_interval(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        opened = _json(_plan(cli, make))
        plan_id = str(opened["plan"])
        replaced = cli(
            "payment",
            "plan-replace",
            "--plan",
            plan_id,
            "--instalments",
            "2",
            "--first-due",
            "2026-05-01",
            "--interval-days",
            "0",
            "--reason",
            "renegotiated",
        )
        assert replaced.code != 0


class TestTheLivePlan:
    def test_a_cancelled_plan_cannot_be_rescheduled(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        opened = _json(_plan(cli, make))
        plan_id = str(opened["plan"])
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "client asked").code == 0
        replaced = cli(
            "payment",
            "plan-replace",
            "--plan",
            plan_id,
            "--instalments",
            "2",
            "--first-due",
            "2026-05-01",
            "--reason",
            "renegotiated",
        )
        assert replaced.code != 0

    def test_a_live_plan_can_be_rescheduled(self, cli: Callable[..., CliResult], make: Factories) -> None:
        opened = _json(_plan(cli, make))
        plan_id = str(opened["plan"])
        replaced = cli(
            "payment",
            "plan-replace",
            "--plan",
            plan_id,
            "--instalments",
            "2",
            "--first-due",
            "2026-05-01",
            "--reason",
            "renegotiated",
        )
        assert replaced.code == 0
