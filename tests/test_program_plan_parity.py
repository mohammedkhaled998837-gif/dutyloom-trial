"""A preference program can be moved on paper before it moves on the file.

Deactivating a program stops it granting preference on new assessments, so each plan runs the same
write inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlans:
    def test_the_three_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["program"]).commands
        for name in ("extend", "activate", "deactivate"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_deactivation_leaves_it_granting(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        code = make.program()
        planned = cli("program", "deactivate", code, "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("program", "show", code).payload["rows"][0]["active"] is True

    def test_the_write_stops_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        code = make.program()
        assert cli("program", "deactivate", code).code == 0
        assert cli("program", "show", code).payload["rows"][0]["active"] is False

    def test_a_planned_extension_leaves_the_last_day_alone(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        code = make.program()
        planned = cli("program", "extend", code, "--to", "2027-06-30", "--dry-run")
        assert planned.code == 0
        assert cli("program", "show", code).payload["rows"][0]["valid_to"] == "2026-12-31"

    def test_the_plan_refuses_an_unknown_program_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.program()
        planned = cli("program", "activate", "NOPE", "--dry-run")
        written = cli("program", "activate", "NOPE")
        assert planned.code == written.code == 2
