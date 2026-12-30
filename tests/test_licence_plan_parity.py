"""A licence can be extended, revoked and renewed on paper first.

Each of these three decides whether a line may claim an authority's permission, so the plan runs
the same service call inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


def _id_of(cli: Callable[..., CliResult], reference: str) -> str:
    for row in cli("licence", "list").payload["rows"]:
        if row["reference"] == reference:
            return str(row["id"])
    raise AssertionError(f"no licence {reference}")


class TestThePlans:
    def test_the_three_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["licence"]).commands
        for name in ("extend", "revoke", "renew"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_extension_leaves_the_last_day_alone(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        licence = _id_of(cli, make.licence())
        planned = cli("licence", "extend", "--licence", licence, "--to", "2027-06-30", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("licence", "show", "--licence", licence).payload["rows"][0]["valid_to"] == "2026-12-31"

    def test_the_write_moves_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        licence = _id_of(cli, make.licence())
        assert cli("licence", "extend", "--licence", licence, "--to", "2027-06-30").code == 0
        assert cli("licence", "show", "--licence", licence).payload["rows"][0]["valid_to"] == "2027-06-30"

    def test_a_planned_revocation_leaves_it_live(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        licence = _id_of(cli, make.licence())
        planned = cli("licence", "revoke", "--licence", licence, "--reason", "withdrawn", "--dry-run")
        assert planned.code == 0
        assert cli("licence", "show", "--licence", licence).payload["rows"][0]["revoked_at"] is None

    def test_the_plan_refuses_a_renewal_onto_a_used_reference_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        first = _id_of(cli, make.licence(reference="LIC-A"))
        _id_of(cli, make.licence(reference="LIC-B"))
        args = (
            "licence",
            "renew",
            "--licence",
            first,
            "--reference",
            "LIC-B",
            "--from",
            "2027-01-01",
            "--to",
            "2027-12-31",
        )
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code
