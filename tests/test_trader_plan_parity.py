"""A hold can be tried before it lands.

Holding a trader stops every new declaration at the door, so `trader hold` and `trader release` run
their write inside a savepoint and roll it back when `--dry-run` is given.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_two_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["trader"]).commands
        for name in ("hold", "release"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_hold_leaves_the_trader_active(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        code = seeded["trader"]
        planned = cli("trader", "hold", code, "--reason", "unpaid", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("trader", "show", code).payload["rows"][0]["status"] == "active"

    def test_the_write_holds_him(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        code = seeded["trader"]
        assert cli("trader", "hold", code, "--reason", "unpaid").code == 0
        assert cli("trader", "show", code).payload["rows"][0]["status"] == "blocked"

    def test_the_plan_refuses_a_missing_trader_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("trader", "release", "NOPE", "--dry-run")
        written = cli("trader", "release", "NOPE")
        assert planned.code == written.code == 2
