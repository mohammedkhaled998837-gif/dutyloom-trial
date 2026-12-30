"""``payment plan-cancel``: calling an agreement off without losing what was paid."""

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


def _plan(cli: Callable[..., CliResult], lodged: dict[str, str], *, instalments: int = 3) -> str:
    opened = cli(
        "payment",
        "plan-open",
        "--assessment",
        lodged["assessment_id"],
        "--instalments",
        str(instalments),
        "--first-due",
        "2026-12-01",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["plan"])


def _pay_first(cli: Callable[..., CliResult], lodged: dict[str, str], plan_id: str, amount: str) -> None:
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
    payment_id = str(paid.payload["payment"]["id"])
    applied = cli(
        "payment",
        "plan-pay",
        "--plan",
        plan_id,
        "--next",
        "--payment",
        payment_id,
        "--amount",
        amount,
    )
    assert applied.code == 0, applied.text


class TestCancelPlan:
    def test_a_plan_can_be_called_off(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        cancelled = _json(
            cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "trader stopped paying")
        )
        assert cancelled["cancelled_at"] is not None
        assert cancelled["cancel_reason"] == "trader stopped paying"

    def test_a_cancelled_plan_leaves_the_open_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        assert _json(cli("payment", "plan-list"))["plans"] == 1
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "agreement dropped").code == 0
        assert _json(cli("payment", "plan-list"))["plans"] == 0

    def test_what_was_paid_stays_on_the_record(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        first = _json(cli("payment", "plan-show", "--plan", plan_id))["rows"][0]["rows"][0]
        _pay_first(cli, lodged, plan_id, str(first["amount"]).lstrip("$"))
        cancelled = _json(cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "stopped paying"))
        assert cancelled["paid"] == first["amount"]
        assert cancelled["outstanding"] != cancelled["total"]

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "   ").code != 0
        assert _json(cli("payment", "plan-show", "--plan", plan_id))["cancelled_at"] is None

    def test_a_plan_cannot_be_called_off_twice(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "stopped paying").code == 0
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "again").code != 0

    def test_a_fully_paid_plan_is_closed_not_cancelled(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged, instalments=1)
        only = _json(cli("payment", "plan-show", "--plan", plan_id))["rows"][0]["rows"][0]
        _pay_first(cli, lodged, plan_id, str(only["amount"]).lstrip("$"))
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "too late").code != 0

    def test_an_unknown_plan_is_an_error(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("payment", "plan-cancel", "--plan", "pln-NOPE", "--reason", "x").code != 0
