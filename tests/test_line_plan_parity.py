"""Every line edit can be read before it lands.

Adding, changing, moving, splitting, reordering, copying and removing a line all change what the
assessment will charge, so each door runs its service call inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

import click

from tests.conftest import CliResult
from tests.factories import Factories

DOORS = (
    "add-line",
    "remove-line",
    "edit-line",
    "move-line",
    "split-line",
    "reorder-line",
    "duplicate-line",
    "set-line-preference",
    "set-line-licence",
    "set-costs",
)


def _lines(cli: Callable[..., CliResult], number: str) -> list[dict[str, Any]]:
    return cli("declaration", "lines", number).payload["rows"]


def _one_line(cli: Callable[..., CliResult], make: Factories, **opts: str) -> tuple[str, str]:
    """A draft declaration with one line; returns the number and the line id."""
    number = make.declaration()
    payload = make.line(number, **opts)
    return number, str(payload["rows"][0]["id"])


class TestThePlans:
    def test_every_line_door_offers_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["declaration"]).commands
        for name in DOORS:
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_line_is_not_added(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        planned = cli(
            "declaration",
            "add-line",
            "--declaration",
            number,
            "--heading",
            "8471.30",
            "--description",
            "laptop",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert _lines(cli, number) == []

    def test_the_write_adds_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number, _ = _one_line(cli, make)
        assert len(_lines(cli, number)) == 1

    def test_a_planned_change_leaves_the_line_alone(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number, line_id = _one_line(cli, make, unit_price="100")
        planned = cli(
            "declaration",
            "edit-line",
            "--declaration",
            number,
            "--line",
            line_id,
            "--unit-price",
            "250",
            "--dry-run",
        )
        assert planned.code == 0
        assert _lines(cli, number)[0]["unit_price"] == "EUR 100.00"

    def test_a_planned_split_leaves_one_line(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number, line_id = _one_line(cli, make, quantity="10")
        planned = cli(
            "declaration",
            "split-line",
            "--declaration",
            number,
            "--line",
            line_id,
            "--quantity",
            "4",
            "--dry-run",
        )
        assert planned.code == 0
        assert len(_lines(cli, number)) == 1

    def test_the_plan_refuses_a_line_on_a_closed_declaration_like_the_write(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        shown = cli("declaration", "show", "--declaration", number).payload["rows"][0]
        line_id = str(shown["lines"][0]["id"])
        args = ("declaration", "duplicate-line", "--declaration", number, "--line", line_id)
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
