"""A bond close can be seen before it is done.

`bond close` was the last command that retires something with no way to look first. The plan runs
the same `BondService.close` inside a savepoint and rolls it back, so it refuses exactly what the
write refuses - a facility with something still deferred under it - and leaves the row alone.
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

        command = cast(click.Group, cli.commands["bond"]).commands["close"]
        assert any(param.name == "dry_run" for param in command.params)

    def test_the_plan_leaves_the_facility_open(self, cli: Callable[..., CliResult], make: Factories) -> None:
        reference = make.bond()
        planned = cli("bond", "close", reference, "--reason", "underwriter withdrew", "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        shown = cli("bond", "show", reference).payload
        assert shown["state"] == "active"

    def test_the_write_closes_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        reference = make.bond()
        assert cli("bond", "close", reference, "--reason", "underwriter withdrew").code == 0
        assert cli("bond", "show", reference).payload["state"] == "closed"

    def test_the_plan_refuses_what_the_write_refuses(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        reference = make.bond()
        planned = cli("bond", "close", reference, "--reason", "  ", "--dry-run")
        written = cli("bond", "close", reference, "--reason", "  ")
        assert planned.code == written.code == 2
