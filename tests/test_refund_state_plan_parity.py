"""A refund's decision and its payment can be seen before they are recorded.

`refund-decide` and `refund-pay` both move a claim to a state the desk reports on. Each plan runs
the same call inside a savepoint and rolls it back, so the claim is where it was and the report is
the one the write would produce.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlan:
    def test_the_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        refunds = cast(click.Group, cli.commands["payment"]).commands
        for name in ("refund-decide", "refund-pay"):
            assert any(param.name == "dry_run" for param in refunds[name].params), name

    def test_the_plan_refuses_like_the_write(self, cli: Callable[..., CliResult], make: Factories) -> None:
        # An unknown claim is refused the same way whichever door asks.
        planned = cli("payment", "refund-decide", "--claim", "nope", "--approve", "--dry-run")
        written = cli("payment", "refund-decide", "--claim", "nope", "--approve")
        assert planned.code == written.code == 2

    def test_paying_an_unknown_claim_is_refused_alike(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        planned = cli("payment", "refund-pay", "--claim", "nope", "--reference", "BANK-1", "--dry-run")
        written = cli("payment", "refund-pay", "--claim", "nope", "--reference", "BANK-1")
        assert planned.code == written.code == 2
