"""Quota room can be opened, closed and handed back on paper first.

Closing a quota or releasing room changes what a line may claim, so each plan runs the same write
inside a savepoint and rolls it back.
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

        commands = cast(click.Group, cli.commands["quota"]).commands
        for name in ("open", "close", "release"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_open_leaves_no_quota(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "10",
            "--rate",
            "2%",
            "--from",
            "2026-03-01",
            "--to",
            "2026-03-31",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("quota", "list").payload["rows"] == []

    def test_the_write_opens_it(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30")
        assert cli("quota", "show", "--quota", quota).code == 0

    def test_the_plan_refuses_a_closed_quota_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30")
        assert cli("quota", "close", quota).code == 0
        planned = cli("quota", "release", "--quota", quota, "--quantity", "1", "--reason", "x", "--dry-run")
        written = cli("quota", "release", "--quota", quota, "--quantity", "1", "--reason", "x")
        assert planned.code == written.code


class TestTheOtherTwo:
    def test_extend_and_reopen_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["quota"]).commands
        for name in ("extend", "reopen"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_extension_leaves_the_last_day(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30")
        planned = cli("quota", "extend", "--quota", quota, "--to", "2027-06-30", "--dry-run")
        assert planned.code == 0
        shown = cli("quota", "show", "--quota", quota).payload["rows"][0]
        assert shown["period_end"] != "2027-06-30"

    def test_the_plan_refuses_a_reopen_of_an_open_quota_like_the_write(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30")
        args = ("quota", "reopen", "--quota", quota, "--reason", "mistake")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code
