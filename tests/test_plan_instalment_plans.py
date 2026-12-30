"""A payment plan can be opened, moved and paid on paper first.

A plan splits a real balance over real dates, so each plan runs its write inside a savepoint and
rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click
import pytest

from tests.conftest import CliResult


@pytest.fixture
def plan(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    """A three-part plan on the lodged assessment."""
    payload = cli(
        "payment",
        "plan-open",
        "--assessment",
        lodged["assessment_id"],
        "--instalments",
        "3",
        "--first-due",
        "2026-04-01",
    ).payload
    assert payload is not None
    return str(payload["plan"])


class TestThePlans:
    def test_every_moving_door_offers_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["payment"]).commands
        for name in (
            "plan-open",
            "plan-cancel",
            "plan-close",
            "plan-shift",
            "plan-pay",
            "plan-move",
            "plan-amend",
            "plan-payoff",
            "plan-replace",
        ):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_open_leaves_no_plan(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        planned = cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "3",
            "--first-due",
            "2026-04-01",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert cli("payment", "plan-list").payload["rows"] == []

    def test_the_write_opens_it(self, cli: Callable[..., CliResult], plan: str) -> None:
        assert cli("payment", "plan-show", "--plan", plan).code == 0

    def test_a_planned_shift_leaves_the_dates(self, cli: Callable[..., CliResult], plan: str) -> None:
        before = cli("payment", "plan-show", "--plan", plan).payload["schedule"][0]["due_on"]
        planned = cli(
            "payment", "plan-shift", "--plan", plan, "--days", "10", "--reason", "grace", "--dry-run"
        )
        assert planned.code == 0
        after = cli("payment", "plan-show", "--plan", plan).payload["schedule"][0]["due_on"]
        assert after == before

    def test_a_planned_cancel_leaves_it_running(self, cli: Callable[..., CliResult], plan: str) -> None:
        planned = cli("payment", "plan-cancel", "--plan", plan, "--reason", "called off", "--dry-run")
        assert planned.code == 0
        assert cli("payment", "plan-show", "--plan", plan).payload["cancelled_at"] is None

    def test_the_plan_refuses_a_second_instalment_pay_like_the_write(
        self, cli: Callable[..., CliResult], plan: str
    ) -> None:
        args = (
            "payment",
            "plan-pay",
            "--plan",
            plan,
            "--instalment",
            "1",
            "--payment",
            "nope",
            "--amount",
            "10",
        )
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
