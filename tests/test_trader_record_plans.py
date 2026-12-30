"""A trader's details and his ceiling can be changed on paper first.

The ceiling decides how much duty he may owe at once, so a plan has to leave it exactly as it was.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_two_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["trader"]).commands
        for name in ("update", "credit-limit"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_change_leaves_the_details(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        code = seeded["trader"]
        planned = cli("trader", "update", code, "--email", "new@example.test", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("trader", "show", code).payload["rows"][0]["email"] != "new@example.test"

    def test_the_write_changes_them(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        code = seeded["trader"]
        assert cli("trader", "update", code, "--email", "new@example.test").code == 0
        assert cli("trader", "show", code).payload["rows"][0]["email"] == "new@example.test"

    def test_a_planned_ceiling_leaves_the_limit(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        code = seeded["trader"]
        before = cli("trader", "credit-limit", code, "--limit", "1000").payload["credit_limit"]
        planned = cli("trader", "credit-limit", code, "--limit", "50", "--dry-run")
        assert planned.code == 0
        assert planned.payload["credit_limit"] != before
        assert cli("trader", "credit-limit", code, "--limit", "1000").payload["credit_limit"] == before

    def test_the_plan_refuses_both_flags_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        code = seeded["trader"]
        args = ("trader", "credit-limit", code, "--limit", "10", "--clear")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
