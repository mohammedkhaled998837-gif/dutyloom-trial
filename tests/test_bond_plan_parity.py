"""Deferring duty against a bond can be read before it lands.

A deferral moves real room on a bond, so `bond defer`, `bond settle` and `bond adjust` run their
write inside a savepoint and roll it back when `--dry-run` is given.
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

        commands = cast(click.Group, cli.commands["bond"]).commands
        for name in ("defer", "settle", "adjust"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_deferral_leaves_the_room_alone(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond()
        number = lodged["declaration"]
        planned = cli(
            "bond",
            "defer",
            "--bond",
            reference,
            "--declaration",
            number,
            "--amount",
            "100",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("bond", "show", reference).payload["rows"][0]["used"] == "$0.00"

    def test_the_write_moves_it(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond()
        number = lodged["declaration"]
        assert cli("bond", "defer", "--bond", reference, "--declaration", number, "--amount", "100").code == 0
        assert cli("bond", "show", reference).payload["rows"][0]["used"] == "$100.00"

    def test_the_plan_refuses_a_shrink_below_the_room_in_use_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond(limit="1000")
        number = lodged["declaration"]
        assert cli("bond", "defer", "--bond", reference, "--declaration", number, "--amount", "400").code == 0
        args = ("bond", "adjust", "--bond", reference, "--limit", "100", "--reason", "shrink")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
        assert cli("bond", "show", reference).payload["rows"][0]["limit"] == "$1,000.00"
