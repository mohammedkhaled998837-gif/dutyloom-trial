"""Renewing a bond, moving deferred duty and running a bonded movement can all be read first.

Each of these moves real room or a real deadline, so every door runs its service call inside a
savepoint and rolls it back when `--dry-run` is given.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlans:
    def test_the_five_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["bond"]).commands
        for name in ("renew", "transfer", "transit-open", "transit-close", "transit-extend"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_renewal_leaves_the_old_bond_alone(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        reference = make.bond()
        planned = cli(
            "bond",
            "renew",
            "--bond",
            reference,
            "--reference",
            "BND-NEXT",
            "--valid-until",
            "2027-12-31T00:00:00Z",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        references = [row["reference"] for row in cli("bond", "list").payload["rows"]]
        assert references == [reference]

    def test_the_write_issues_the_new_bond(self, cli: Callable[..., CliResult], make: Factories) -> None:
        reference = make.bond()
        assert (
            cli(
                "bond",
                "renew",
                "--bond",
                reference,
                "--reference",
                "BND-NEXT",
                "--valid-until",
                "2027-12-31T00:00:00Z",
            ).code
            == 0
        )
        references = [row["reference"] for row in cli("bond", "list").payload["rows"]]
        assert "BND-NEXT" in references

    def test_a_planned_movement_leaves_no_transit(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond()
        planned = cli(
            "bond",
            "transit-open",
            "--declaration",
            lodged["declaration"],
            "--bond",
            reference,
            "--destination",
            "NLRTM",
            "--days",
            "10",
            "--dry-run",
        )
        assert planned.code == 0
        assert cli("bond", "transit-list").payload["rows"] == []

    def test_the_plan_refuses_an_unknown_transit_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.bond()
        planned = cli("bond", "transit-close", "--transit", "nope", "--dry-run")
        written = cli("bond", "transit-close", "--transit", "nope")
        assert planned.code == written.code == 2
