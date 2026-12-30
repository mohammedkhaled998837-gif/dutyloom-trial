"""A rate change can be read before it is written.

The tax rate, the fee, the late-interest rate and the write-off limit all decide what later
assessments charge, so each plan runs the write inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_four_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["config"]).commands
        for name in ("set-tax-rate", "set-fee", "set-late-interest", "set-write-off-limit"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_tax_rate_leaves_the_setting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = cli("config", "show").payload["tax_rate"]
        planned = cli("config", "set-tax-rate", "17%", "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert planned.payload["tax_rate"] == "17%"
        assert cli("config", "show").payload["tax_rate"] == before

    def test_the_write_sets_it(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("config", "set-tax-rate", "17%").code == 0
        assert cli("config", "show").payload["tax_rate"] == "17%"

    def test_a_planned_limit_leaves_the_setting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = cli("config", "show").payload["write_off_limit"]
        planned = cli("config", "set-write-off-limit", "500", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["write_off_limit"] == "$500.00"
        assert cli("config", "show").payload["write_off_limit"] == before

    def test_the_plan_refuses_a_bad_rate_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("config", "set-tax-rate", "not-a-rate", "--dry-run")
        written = cli("config", "set-tax-rate", "not-a-rate")
        assert planned.code == written.code == 2
