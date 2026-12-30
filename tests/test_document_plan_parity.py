"""A paper can be filed and taken off on paper first.

`declaration attach` and `declaration detach` change what a lodgement check will see, so both plans
run the same service call inside a savepoint and roll it back.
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

        commands = cast(click.Group, cli.commands["declaration"]).commands
        for name in ("attach", "detach"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_filed_paper_is_not_filed_by_the_plan(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        planned = cli(
            "declaration",
            "attach",
            "--declaration",
            number,
            "--kind",
            "invoice",
            "--reference",
            "INV-1",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("declaration", "documents", number).payload["rows"] == []

    def test_the_write_files_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        make.document(number, reference="INV-1")
        assert len(cli("declaration", "documents", number).payload["rows"]) == 1

    def test_the_plan_refuses_a_duplicate_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.document(number, reference="INV-1")
        args = ("declaration", "attach", "--declaration", number, "--kind", "invoice", "--reference", "INV-1")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code
