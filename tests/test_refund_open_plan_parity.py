"""A refund claim's dry run is the real claim, rolled back.

`refund-open` was the last command that opens something without a way to see what it would do.
The plan runs `open_claim` inside a savepoint, so it refuses exactly what the write refuses and
leaves the ledger untouched.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


def _overpaid(cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]) -> str:
    """A declaration paid beyond its assessment, so there is something to claim back."""
    make.payment(amount="50.00", allocate=True)
    return lodged["assessment_id"]


class TestThePlan:
    def test_the_command_offers_a_plan(self) -> None:
        from dutyloom.cli.app import cli

        command = cast(click.Group, cli.commands["payment"]).commands["refund-open"]
        assert any(param.name == "dry_run" for param in command.params)

    def test_the_plan_refuses_what_the_write_refuses(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        make.payment(amount="50.00")
        assessment_id = lodged["assessment_id"]
        planned = cli(
            "payment",
            "refund-open",
            "--assessment",
            assessment_id,
            "--amount",
            "0",
            "--reason",
            "nothing",
            "--dry-run",
        )
        written = cli(
            "payment",
            "refund-open",
            "--assessment",
            assessment_id,
            "--amount",
            "0",
            "--reason",
            "nothing",
        )
        assert planned.code == written.code == 2
