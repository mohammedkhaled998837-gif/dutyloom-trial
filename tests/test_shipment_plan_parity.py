"""A shipment can be moved through its states on paper first.

Arriving, rescheduling, cancelling, closing and reopening all decide whether declarations on the
consignment may still be worked, so each plan runs the write inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_five_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["shipment"]).commands
        for name in ("arrive", "reschedule", "cancel", "close", "reopen"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_arrival_leaves_it_expected(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        reference = "SHP-1"
        planned = cli("shipment", "arrive", reference, "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("shipment", "show", reference).payload["rows"][0]["status"] == "expected"

    def test_the_write_arrives_it(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        assert cli("shipment", "show", "SHP-1").payload["rows"][0]["status"] == "arrived"

    def test_a_planned_reschedule_leaves_the_arrival(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-04-01T09:00:00Z", "--dry-run")
        assert planned.code == 0
        shown = cli("shipment", "show", "SHP-1").payload["rows"][0]
        assert shown["arrival_at"] == "2026-03-01T09:00:00+00:00"

    def test_the_plan_refuses_a_close_that_is_not_closable_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli("shipment", "close", "SHP-1", "--dry-run")
        written = cli("shipment", "close", "SHP-1")
        assert planned.code == written.code
