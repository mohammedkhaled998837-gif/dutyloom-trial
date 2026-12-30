"""A dispute can be opened and settled on paper before it is opened for real.

Opening a dispute stops the clock on a charge and settling one can give money back. Both plans run
the same service call inside a savepoint and roll it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlans:
    def test_the_two_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        disputes = cast(click.Group, cli.commands["dispute"]).commands
        for name in ("open", "settle"):
            assert any(param.name == "dry_run" for param in disputes[name].params), name

    def test_an_open_plan_leaves_the_charge_alone(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        planned = cli("dispute", "open", "--declaration", number, "--reason", "misclassified", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("dispute", "list").payload["rows"] == []

    def test_the_write_opens_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        assert cli("dispute", "open", "--declaration", number, "--reason", "misclassified").code == 0
        assert len(cli("dispute", "list").payload["rows"]) == 1

    def test_the_plan_refuses_what_the_write_refuses(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        planned = cli("dispute", "settle", "--dispute", "nope", "--resolution", "agreed", "--dry-run")
        written = cli("dispute", "settle", "--dispute", "nope", "--resolution", "agreed")
        assert planned.code == written.code == 2
