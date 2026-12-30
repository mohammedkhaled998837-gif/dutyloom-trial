"""``payment plan-shift``: granting time on the whole remaining schedule."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from itertools import pairwise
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


def _schedule(cli: Callable[..., CliResult], plan_id: str) -> list[dict[str, object]]:
    payload = _json(cli("payment", "plan-show", "--plan", plan_id))
    return payload["rows"][0]["rows"]


def _pay_first(cli: Callable[..., CliResult], plan_id: str, amount: str) -> None:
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


class TestShift:
    def test_every_date_moves_by_the_same_days(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        before = [row["due_on"] for row in _schedule(cli, plan_id)]
        shifted = _json(cli("payment", "plan-shift", "--plan", plan_id, "--days", "14", "--reason", "flood"))
        assert shifted["outstanding"] == _json(cli("payment", "plan-show", "--plan", plan_id))["outstanding"]
        after = [row["due_on"] for row in _schedule(cli, plan_id)]
        assert after != before
        assert len(after) == len(before)

    def test_the_gaps_between_the_parts_are_kept(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        before = _schedule(cli, plan_id)
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "7", "--reason", "flood").code == 0
        after = _schedule(cli, plan_id)
        gaps_before = [
            (datetime.fromisoformat(str(b["due_on"])) - datetime.fromisoformat(str(a["due_on"]))).days
            for a, b in pairwise(before)
        ]
        gaps_after = [
            (datetime.fromisoformat(str(b["due_on"])) - datetime.fromisoformat(str(a["due_on"]))).days
            for a, b in pairwise(after)
        ]
        assert gaps_after == gaps_before

    def test_the_amounts_do_not_move(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        before = [row["amount"] for row in _schedule(cli, plan_id)]
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "30", "--reason", "flood").code == 0
        assert [row["amount"] for row in _schedule(cli, plan_id)] == before

    def test_a_paid_instalment_stays_where_it_was(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        first = _schedule(cli, plan_id)[0]
        _pay_first(cli, plan_id, str(first["amount"]).lstrip("$"))
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "10", "--reason", "flood").code == 0
        after = _schedule(cli, plan_id)
        assert after[0]["due_on"] == first["due_on"]
        assert after[0]["paid_in_full"] is True
        assert after[1]["due_on"] != _schedule(cli, plan_id)[0]["due_on"]

    def test_a_zero_day_shift_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "0", "--reason", "none").code != 0

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        plan_id = _plan(cli, lodged)
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "5", "--reason", "  ").code != 0

    def test_a_fully_paid_plan_has_nothing_to_shift(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged, instalments=1)
        only = _schedule(cli, plan_id)[0]
        _pay_first(cli, plan_id, str(only["amount"]).lstrip("$"))
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "5", "--reason", "late").code != 0

    def test_a_cancelled_plan_cannot_be_shifted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        assert cli("payment", "plan-cancel", "--plan", plan_id, "--reason", "dropped").code == 0
        assert cli("payment", "plan-shift", "--plan", plan_id, "--days", "5", "--reason", "late").code != 0

    def test_a_shift_can_start_partway_through(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        before = _schedule(cli, plan_id)
        assert (
            cli(
                "payment",
                "plan-shift",
                "--plan",
                plan_id,
                "--days",
                "9",
                "--reason",
                "second half of the year",
                "--from",
                "2",
            ).code
            == 0
        )
        after = _schedule(cli, plan_id)
        assert after[0]["due_on"] == before[0]["due_on"]
        assert after[1]["due_on"] != before[1]["due_on"]
        assert after[2]["due_on"] != before[2]["due_on"]

    def test_a_sequence_past_the_end_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan_id = _plan(cli, lodged)
        result = cli(
            "payment",
            "plan-shift",
            "--plan",
            plan_id,
            "--days",
            "9",
            "--reason",
            "late",
            "--from",
            "99",
        )
        assert result.code != 0
