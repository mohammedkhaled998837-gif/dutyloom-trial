"""A rate and a duty term can be changed on paper first.

Both of these decide what every later assessment charges, so a plan has to leave the store exactly
as it found it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_two_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        assert any(
            p.name == "dry_run" for p in cast(click.Group, cli.commands["fx"]).commands["record"].params
        )
        assert any(
            p.name == "dry_run" for p in cast(click.Group, cli.commands["tariff"]).commands["set-duty"].params
        )

    def test_a_planned_rate_is_not_recorded(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli(
            "fx",
            "record",
            "--currency",
            "EUR",
            "--rate",
            "1.09",
            "--effective-from",
            "2026-03-01T00:00:00Z",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        rows = cli("fx", "list", "--currency", "EUR").payload["rows"]
        assert [row["effective_from"] for row in rows] == ["2026-01-01T00:00:00+00:00"]

    def test_the_write_records_it(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "EUR",
                "--rate",
                "1.09",
                "--effective-from",
                "2026-03-01T00:00:00Z",
            ).code
            == 0
        )
        assert len(cli("fx", "list", "--currency", "EUR").payload["rows"]) == 2

    def test_a_planned_term_change_leaves_the_rate(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        code = "8471.30"
        planned = cli("tariff", "set-duty", code, "--ad-valorem", "30%", "--dry-run")
        assert planned.code == 0
        shown = cli("tariff", "show", code).payload["rows"][0]
        assert shown["ad_valorem_rate"] != "30%"

    def test_the_plan_refuses_an_unknown_heading_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("tariff", "set-duty", "0000.00", "--ad-valorem", "30%", "--dry-run")
        written = cli("tariff", "set-duty", "0000.00", "--ad-valorem", "30%")
        assert planned.code == written.code == 2
