"""``payment plan-replace``: renegotiating an agreement in one act."""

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


def _pay_first(cli: Callable[..., CliResult], plan_id: str) -> str:
    first = _json(cli("payment", "plan-show", "--plan", plan_id))["rows"][0]["rows"][0]
    amount = str(first["amount"]).lstrip("$")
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
    return amount


class TestReplace:
    def test_a_new_schedule_replaces_the_old_one(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        old = _plan(cli, lodged)
        new = _json(
            cli(
                "payment",
                "plan-replace",
                "--plan",
                old,
                "--instalments",
                "2",
                "--first-due",
                "2027-01-15",
                "--reason",
                "client asked for a longer run",
            )
        )
        assert new["id"] == old
        assert new["instalments"] == 2
        assert new["cancelled_at"] is None
        assert _json(cli("payment", "plan-list"))["plans"] == 1

    def test_the_renegotiation_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        old = _plan(cli, lodged)
        assert (
            cli(
                "payment",
                "plan-replace",
                "--plan",
                old,
                "--instalments",
                "2",
                "--first-due",
                "2027-01-15",
                "--reason",
                "client asked for a longer run",
            ).code
            == 0
        )
        rows = _json(cli("audit", "list", "--entity", "payment_plan"))["rows"]
        actions = {row["action"] for row in rows if row["entity_id"] == old}
        assert "cancel" in actions
        assert "replace" in actions
        assert _json(cli("payment", "plan-show", "--plan", old))["cancelled_at"] is None

    def test_what_was_paid_is_not_asked_for_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        old = _plan(cli, lodged)
        paid = _pay_first(cli, old)
        new = _json(
            cli(
                "payment",
                "plan-replace",
                "--plan",
                old,
                "--instalments",
                "2",
                "--first-due",
                "2027-01-15",
                "--reason",
                "renegotiated",
            )
        )
        total = float(str(new["total"]).lstrip("$").replace(",", ""))
        assert total > 0
        old_plan = _json(cli("payment", "plan-show", "--plan", old))
        assert old_plan["paid"] == f"${paid}"  # the instalment that was met stays on the record
        assert old_plan["instalments"] == 3  # one paid, two new

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        old = _plan(cli, lodged)
        result = cli(
            "payment",
            "plan-replace",
            "--plan",
            old,
            "--instalments",
            "2",
            "--first-due",
            "2027-01-15",
            "--reason",
            "  ",
        )
        assert result.code != 0
        assert _json(cli("payment", "plan-show", "--plan", old))["instalments"] == 3

    def test_a_cancelled_plan_cannot_be_replaced(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        old = _plan(cli, lodged)
        assert cli("payment", "plan-cancel", "--plan", old, "--reason", "dropped").code == 0
        result = cli(
            "payment",
            "plan-replace",
            "--plan",
            old,
            "--instalments",
            "2",
            "--first-due",
            "2027-01-15",
            "--reason",
            "again",
        )
        assert result.code != 0

    def test_a_settled_plan_has_nothing_to_renegotiate(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        old = _plan(cli, lodged, instalments=1)
        _pay_first(cli, old)
        result = cli(
            "payment",
            "plan-replace",
            "--plan",
            old,
            "--instalments",
            "2",
            "--first-due",
            "2027-01-15",
            "--reason",
            "too late",
        )
        assert result.code != 0

    def test_a_bad_first_due_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        old = _plan(cli, lodged)
        result = cli(
            "payment",
            "plan-replace",
            "--plan",
            old,
            "--instalments",
            "2",
            "--first-due",
            "next month",
            "--reason",
            "renegotiated",
        )
        assert result.code != 0
