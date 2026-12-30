"""``payment plan-close`` and the finished list: an agreement that ended."""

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


def _plan(cli: Callable[..., CliResult], lodged: dict[str, str], *, instalments: int = 1) -> str:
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


def _pay_all(cli: Callable[..., CliResult], plan_id: str) -> None:
    """Pay every instalment on the plan, oldest first."""
    payload = _json(cli("payment", "plan-show", "--plan", plan_id))
    for row in payload["rows"][0]["rows"]:
        amount = str(row["amount"]).lstrip("$")
        if row["paid_in_full"]:
            continue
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


class TestClose:
    def test_a_paid_plan_can_be_closed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        _pay_all(cli, plan_id)
        closed = _json(cli("payment", "plan-close", "--plan", plan_id))
        assert closed["closed_at"] is not None
        assert closed["settled"] is True

    def test_a_closed_plan_leaves_the_open_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        _pay_all(cli, plan_id)
        assert cli("payment", "plan-close", "--plan", plan_id).code == 0
        assert _json(cli("payment", "plan-list"))["plans"] == 0

    def test_an_owing_plan_cannot_be_closed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged, instalments=2)
        assert cli("payment", "plan-close", "--plan", plan_id).code != 0
        assert _json(cli("payment", "plan-list"))["plans"] == 1

    def test_the_finished_list_holds_closed_plans(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        _pay_all(cli, plan_id)
        assert cli("payment", "plan-close", "--plan", plan_id).code == 0
        finished = _json(cli("payment", "plan-list", "--finished"))
        assert finished["plans"] == 1
        assert finished["rows"][0]["id"] == plan_id

    def test_the_finished_list_holds_cancelled_plans(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged, instalments=2)
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "dropped").code == 0
        finished = _json(cli("payment", "plan-list", "--finished"))
        assert finished["plans"] == 1
        assert finished["rows"][0]["cancel_reason"] == "dropped"

    def test_the_finished_list_is_empty_before_anything_ends(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _plan(cli, lodged, instalments=2)
        assert _json(cli("payment", "plan-list", "--finished"))["plans"] == 0

    def test_closing_twice_is_harmless_or_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        _pay_all(cli, plan_id)
        assert cli("payment", "plan-close", "--plan", plan_id).code == 0
        second = cli("payment", "plan-close", "--plan", plan_id)
        assert second.code in {0, 2}
        assert _json(cli("payment", "plan-list", "--finished"))["plans"] == 1

    def test_the_open_list_can_be_narrowed_to_what_is_late(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        late = _plan(cli, lodged, instalments=2)
        assert _json(cli("payment", "plan-list", "--overdue"))["plans"] == 1
        assert _json(cli("payment", "plan-show", "--plan", late))["overdue"] >= 1

    def test_a_plan_that_is_not_late_is_left_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        opened = cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "2",
            "--first-due",
            "2027-06-01",
        )
        assert opened.code == 0, opened.text
        assert _json(cli("payment", "plan-list", "--overdue"))["plans"] == 0

    def test_the_finished_list_keeps_a_closed_plan_out_of_the_late_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        _pay_all(cli, plan_id)
        assert cli("payment", "plan-close", "--plan", plan_id).code == 0
        assert _json(cli("payment", "plan-list", "--overdue"))["plans"] == 0
        assert _json(cli("payment", "plan-list", "--finished"))["plans"] == 1
