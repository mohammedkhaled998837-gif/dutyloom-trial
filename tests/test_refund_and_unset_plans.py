"""Giving money back and clearing a setting can both be read first.

A credit refund is a real transfer out of the account, so the plan has to leave the ledger and the
setting exactly as they were.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_two_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        assert any(
            p.name == "dry_run"
            for p in cast(click.Group, cli.commands["payment"]).commands["credit-refund"].params
        )
        assert any(
            p.name == "dry_run" for p in cast(click.Group, cli.commands["config"]).commands["unset"].params
        )

    def test_a_planned_refund_leaves_the_money(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        held = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
            "--no-allocate",
        )
        assert held.code == 0
        planned = cli(
            "payment",
            "credit-refund",
            "--trader",
            "ACME",
            "--amount",
            "40",
            "--reason",
            "overpaid",
            "--received-at",
            "2026-03-06T10:00:00Z",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("payment", "list", "--trader", "ACME").payload["rows"][0]["unallocated"] == "$100.00"

    def test_the_write_refunds_it(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
            "--no-allocate",
        )
        assert (
            cli(
                "payment",
                "credit-refund",
                "--trader",
                "ACME",
                "--amount",
                "40",
                "--reason",
                "overpaid",
                "--received-at",
                "2026-03-06T10:00:00Z",
            ).code
            == 0
        )

    def test_a_planned_unset_leaves_the_setting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-tax-rate", "17%").code == 0
        planned = cli("config", "unset", "assessment.tax_rate_bp", "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert cli("config", "show").payload["tax_rate"] == "17%"

    def test_the_plan_refuses_both_flags_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("config", "unset", "assessment.tax_rate_bp", "--all", "--dry-run")
        written = cli("config", "unset", "assessment.tax_rate_bp", "--all")
        assert planned.code == written.code == 2
