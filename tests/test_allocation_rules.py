"""Allocation: reversed money, wrong traders, repeat allocations and settlement.

A payment is the one place where several features meet at once. These tests pin
the rules that were wrong: a reversed payment offering its money again, an
allocation that ignored whose payment it was, a second instalment from one payment
hitting a unique key, and a declaration paid in full that never reached paid.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(
    cli: Callable[..., CliResult], amount: str, reference: str, *, allocate: bool = True
) -> dict[str, Any]:
    args = [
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
        "--reference",
        reference,
    ]
    if not allocate:
        args.append("--no-allocate")
    payload = _json(cli(*args))
    return dict(payload["payment"])


class TestReversedPayments:
    def test_reversed_money_cannot_be_applied_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _pay(cli, lodged["total"], "BANK-REV", allocate=False)
        payment_id = str(payment["id"])
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced").code == 0

        applied = cli(
            "payment",
            "apply",
            "--payment",
            payment_id,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "10.00",
        )
        assert applied.code != 0
        assert _json(cli("report", "aging"))["total_outstanding"] == lodged["total"]

    def test_a_reversed_payment_reads_as_having_nothing_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _pay(cli, "50.00", "BANK-REV2", allocate=False)
        payment_id = str(payment["id"])
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced").code == 0
        rows = cli("payment", "list", "--trader", "ACME").rows()
        row = next(item for item in rows if item["id"] == payment_id)
        assert row["unallocated"] == "$0.00"


class TestAllocationGuards:
    def test_another_traders_payment_cannot_settle_this_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("trader", "add", "--code", "OTHER", "--name", "Other Ltd").code == 0
        payment = _json(
            cli(
                "payment",
                "record",
                "--trader",
                "OTHER",
                "--amount",
                "50.00",
                "--method",
                "transfer",
                "--received-at",
                datetime.now(tz=UTC).isoformat(),
                "--no-allocate",
            )
        )
        payment_id = str(dict(payment["payment"])["id"])
        applied = cli(
            "payment",
            "apply",
            "--payment",
            payment_id,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "10.00",
        )
        assert applied.code != 0
        assert _json(cli("report", "aging"))["total_outstanding"] == lodged["total"]

    def test_two_instalments_from_one_payment_do_not_collide(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment = _pay(cli, "60.00", "BANK-PLAN", allocate=False)
        payment_id = str(payment["id"])
        plan = _json(
            cli(
                "payment",
                "plan-open",
                "--assessment",
                lodged["assessment_id"],
                "--instalments",
                "2",
                "--first-due",
                (datetime.now(tz=UTC).date() + timedelta(days=3)).isoformat(),
                "--interval-days",
                "30",
            )
        )
        plan_id = str(plan["plan"])

        first = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--instalment",
            "1",
            "--payment",
            payment_id,
            "--amount",
            "4.00",
        )
        assert first.code == 0, first.text
        second = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--instalment",
            "2",
            "--payment",
            payment_id,
            "--amount",
            "6.00",
        )
        assert second.code == 0, second.text


class TestSettlement:
    def test_paying_in_full_while_lodged_reaches_paid(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("declaration", "create", "--number", "D-9", "--shipment", "SHP-1", "--currency", "EUR")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "D-9",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        )
        lodged = _json(cli("declaration", "lodge", "--declaration", "D-9"))
        total = str(lodged["totals"]["total"]).lstrip("$")
        assert cli("declaration", "show", "--declaration", "D-9").code == 0

        _pay(cli, total, "BANK-LODGED")

        shown = _json(cli("declaration", "show", "--declaration", "D-9"))["rows"][0]
        assert shown["state"] == "paid"

    def test_a_paid_plan_settles_the_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        plan = _json(
            cli(
                "payment",
                "plan-open",
                "--assessment",
                lodged["assessment_id"],
                "--instalments",
                "2",
                "--first-due",
                (datetime.now(tz=UTC).date() + timedelta(days=3)).isoformat(),
                "--interval-days",
                "30",
            )
        )
        plan_id = str(plan["plan"])
        for sequence, amount in (("1", "444.91"), ("2", "444.92")):
            payment = _pay(cli, amount, f"BANK-P{sequence}", allocate=False)
            paid = cli(
                "payment",
                "plan-pay",
                "--plan",
                plan_id,
                "--instalment",
                sequence,
                "--payment",
                str(dict(payment)["id"]),
                "--amount",
                amount,
            )
            assert paid.code == 0, paid.text

        shown = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert shown["state"] == "paid"
