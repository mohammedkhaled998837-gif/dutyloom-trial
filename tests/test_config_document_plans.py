"""The documents and windows a lodgement must meet can be read before they change.

Each of these decides what a lodgement check will refuse tomorrow, so the plan reports the setting
as it would be and leaves the store alone.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult


class TestThePlans:
    def test_the_five_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["config"]).commands
        for name in (
            "set-hold-review",
            "set-lodgement-window",
            "set-drawback",
            "set-required-documents",
            "set-heading-documents",
        ):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_document_list_leaves_the_setting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = cli("config", "show").payload["required_documents"]
        planned = cli("config", "set-required-documents", "--kind", "invoice", "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert planned.payload["rows"] == [{"kind": "invoice"}]
        assert cli("config", "show").payload["required_documents"] == before

    def test_the_write_sets_it(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("config", "set-required-documents", "--kind", "invoice").code == 0
        assert cli("config", "show").payload["required_documents"] == ["invoice"]

    def test_a_planned_window_leaves_the_setting(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = cli("config", "show").payload["lodgement_window_days"]
        planned = cli("config", "set-lodgement-window", "--days", "14", "--dry-run")
        assert planned.code == 0
        assert planned.payload["lodgement_window_days"] == 14
        assert cli("config", "show").payload["lodgement_window_days"] == before

    def test_the_plan_refuses_a_heading_that_is_not_there_like_the_write(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        args = ("config", "set-heading-documents", "--heading", "0000.00", "--kind", "invoice")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
