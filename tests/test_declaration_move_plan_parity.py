"""A declaration's state and its interest can be moved on paper first.

Assessing, amending, discarding and the three interest-waiver doors all write, so each one runs its
service call inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_every_moving_door_offers_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["declaration"]).commands
        for name in (
            "assess",
            "amend",
            "discard",
            "waive-interest",
            "renew-interest-waiver",
            "revoke-interest-waiver",
        ):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_amendment_leaves_the_state(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        planned = cli("declaration", "amend", "--declaration", number, "--reason", "error", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        state = cli("declaration", "show", "--declaration", number).payload["rows"][0]["state"]
        assert state == "assessed"

    def test_the_write_amends_it(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        number = lodged["declaration"]
        assert cli("declaration", "amend", "--declaration", number, "--reason", "error").code == 0
        state = cli("declaration", "show", "--declaration", number).payload["rows"][0]["state"]
        assert state == "amended"

    def test_a_planned_waiver_charges_the_interest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        planned = cli(
            "declaration", "waive-interest", "--declaration", number, "--reason", "dispute", "--dry-run"
        )
        assert planned.code == 0
        renewed = cli(
            "declaration",
            "renew-interest-waiver",
            "--declaration",
            number,
            "--until",
            "2026-12-31",
            "--reason",
            "later",
        )
        assert renewed.code == 2

    def test_the_write_waives_it(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        number = lodged["declaration"]
        assert cli("declaration", "waive-interest", "--declaration", number, "--reason", "dispute").code == 0
        assert (
            cli(
                "declaration",
                "renew-interest-waiver",
                "--declaration",
                number,
                "--until",
                "2026-12-31",
                "--reason",
                "later",
            ).code
            == 0
        )

    def test_the_plan_refuses_a_renewal_with_no_waiver_like_the_write(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        args = (
            "declaration",
            "renew-interest-waiver",
            "--declaration",
            number,
            "--until",
            "2026-12-31",
            "--reason",
            "later",
        )
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
