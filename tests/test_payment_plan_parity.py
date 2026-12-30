"""Money can be recorded and taken back off a charge on paper first.

A recorded payment settles declarations, so a plan must leave the ledger exactly as it found it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


def record(cli: Callable[..., CliResult], *extra: str, amount: str = "889.83") -> CliResult:
    return cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
        *extra,
    )


class TestThePlans:
    def test_the_two_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["payment"]).commands
        for name in ("record", "unapply"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_payment_settles_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        planned = record(cli, "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert planned.payload["settled_declarations"] == ["DECL-1"]
        assert cli("payment", "list", "--trader", "ACME").payload["rows"] == []
        state = cli("declaration", "show", "--declaration", "DECL-1").payload["rows"][0]["state"]
        assert state == "assessed"

    def test_the_write_settles_it(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert record(cli).code == 0
        state = cli("declaration", "show", "--declaration", "DECL-1").payload["rows"][0]["state"]
        assert state == "paid"

    def test_a_planned_unapply_leaves_the_money_on_the_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = record(cli, amount="500")
        payment_id = str(paid.payload["payment"]["id"])
        assessment_id = lodged["assessment_id"]
        planned = cli(
            "payment",
            "unapply",
            "--payment",
            payment_id,
            "--assessment",
            assessment_id,
            "--amount",
            "100",
            "--dry-run",
        )
        assert planned.code == 0
        # The plan flag lives on the envelope now: one place marks every planning answer.
        assert planned.payload["dry_run"] is True
        # The plan reports what the release would leave; the store keeps the whole allocation.
        assert planned.payload["rows"][0]["left"] == "$400.00"
        shown = cli("payment", "show", "--payment", payment_id).payload["rows"][0]
        assert shown["allocations"][0]["amount"] == "$500.00"

    def test_the_plan_refuses_more_than_was_applied_like_the_write(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = record(cli, amount="500")
        payment_id = str(paid.payload["payment"]["id"])
        args = (
            "payment",
            "unapply",
            "--payment",
            payment_id,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "600",
        )
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
