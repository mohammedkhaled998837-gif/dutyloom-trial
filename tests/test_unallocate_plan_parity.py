"""A correction to a payment can be seen before the money moves.

`payment unallocate` takes money off a charge and leaves it unapplied. The plan runs the same
correction inside a savepoint and rolls it back, so the charge is still paid afterwards and the
report is the one the write would produce.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlan:
    def test_the_command_offers_a_plan(self) -> None:
        from dutyloom.cli.app import cli

        command = cast(click.Group, cli.commands["payment"]).commands["unallocate"]
        assert any(param.name == "dry_run" for param in command.params)

    def test_the_plan_refuses_like_the_write(self, cli: Callable[..., CliResult], make: Factories) -> None:
        payment = make.payment(amount="25.00")
        planned = cli(
            "payment",
            "unallocate",
            "--payment",
            payment,
            "--reason",
            "wrong charge",
            "--dry-run",
        )
        written = cli("payment", "unallocate", "--payment", payment, "--reason", "wrong charge")
        # A payment with nothing allocated is refused the same way whichever door asks.
        assert planned.code == written.code
