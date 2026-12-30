"""A payment plan carries a balance from the first instalment to the last.

The plan is the promise the desk makes to a trader in trouble, so each step is checked against what
`plan-show` reports afterwards: what is paid, what is still owed and what the plan's state is.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _open(cli: Callable[..., CliResult], lodged: dict[str, str], parts: str = "3") -> str:
    payload = cli(
        "payment",
        "plan-open",
        "--assessment",
        lodged["assessment_id"],
        "--instalments",
        parts,
        "--first-due",
        "2026-04-01",
    ).payload
    assert payload is not None
    return str(payload["plan"])


def _plan(cli: Callable[..., CliResult], plan: str) -> dict[str, Any]:
    return cli("payment", "plan-show", "--plan", plan).payload


class TestThePlan:
    def test_the_instalments_add_up_to_what_is_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = _open(cli, lodged)
        shown = _plan(cli, plan)
        total = sum(_cents(row["amount"]) for row in shown["schedule"])
        assert total == _cents(shown["total"])
        assert _cents(shown["outstanding"]) == _cents(shown["total"])

    def test_shifting_moves_every_unpaid_date(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = _open(cli, lodged)
        before = [row["due_on"] for row in _plan(cli, plan)["schedule"]]
        assert cli("payment", "plan-shift", "--plan", plan, "--days", "10", "--reason", "grace").code == 0
        after = [row["due_on"] for row in _plan(cli, plan)["schedule"]]
        assert after != before
        assert len(after) == len(before)

    def test_a_cancelled_plan_takes_no_more_instalments(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = _open(cli, lodged)
        assert cli("payment", "plan-cancel", "--plan", plan, "--reason", "called off").code == 0
        assert (
            cli(
                "payment",
                "plan-move",
                "--plan",
                plan,
                "--instalment",
                "1",
                "--due-on",
                "2026-05-01",
                "--reason",
                "late",
            ).code
            == 2
        )

    def test_an_amendment_keeps_the_plan_total(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = _open(cli, lodged)
        total = _cents(_plan(cli, plan)["total"])
        assert (
            cli(
                "payment",
                "plan-amend",
                "--plan",
                plan,
                "--instalment",
                "1",
                "--amount",
                "1.00",
                "--reason",
                "rebalance",
            ).code
            == 0
        )
        assert _cents(_plan(cli, plan)["total"]) == total
