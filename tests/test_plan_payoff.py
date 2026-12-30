"""Paying a plan off in one go.

A trader who comes into the money pays the plan off at once. Doing it an
instalment at a time is where a part gets missed: the plan sits one short, the
schedule keeps sending reminders and the ageing report counts a paid balance.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _plan(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    payload = _json(
        cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "3",
            "--first-due",
            "2026-04-01",
        )
    )
    return str(payload["plan"])


def _payment(cli: Callable[..., CliResult], amount: str) -> str:
    payload = _json(
        cli(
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
    )
    return str(payload["payment"]["id"])


class TestPayOff:
    def test_every_instalment_is_paid(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "plan-payoff", "--plan", plan_id, "--payment", payment_id))
        assert payload["paid"] == 3
        assert payload["plan"]["outstanding"] == "$0.00"

    def test_the_plan_closes(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "plan-payoff", "--plan", plan_id, "--payment", payment_id))
        assert payload["plan"]["settled"] is True

    def test_the_declaration_is_paid(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        assert cli("payment", "plan-payoff", "--plan", plan_id, "--payment", payment_id).code == 0
        declaration = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert declaration["state"] == "paid"

    def test_a_partly_paid_plan_finishes(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        first = _payment(cli, "200.00")
        assert (
            cli(
                "payment",
                "plan-pay",
                "--plan",
                plan_id,
                "--next",
                "--payment",
                first,
                "--amount",
                "200.00",
            ).code
            == 0
        )
        rest = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "plan-payoff", "--plan", plan_id, "--payment", rest))
        assert payload["plan"]["outstanding"] == "$0.00"


class TestRefusals:
    def test_a_payment_that_does_not_cover_the_plan_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        payment_id = _payment(cli, "100.00")
        refused = cli("payment", "plan-payoff", "--plan", plan_id, "--payment", payment_id)
        assert refused.code != 0
        assert _json(cli("payment", "plan-show", "--plan", plan_id))["outstanding"] == lodged["total"]

    def test_a_settled_plan_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        first = _payment(cli, lodged["total"].lstrip("$"))
        assert cli("payment", "plan-payoff", "--plan", plan_id, "--payment", first).code == 0
        second = _payment(cli, "50.00")
        assert cli("payment", "plan-payoff", "--plan", plan_id, "--payment", second).code != 0

    def test_a_cancelled_plan_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "trader went quiet").code == 0
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        assert cli("payment", "plan-payoff", "--plan", plan_id, "--payment", payment_id).code != 0

    def test_an_unknown_plan_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payment_id = _payment(cli, "10.00")
        assert cli("payment", "plan-payoff", "--plan", "pln-NOPE", "--payment", payment_id).code != 0
