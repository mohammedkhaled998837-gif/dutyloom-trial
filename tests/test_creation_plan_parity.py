"""Opening a record can be read before it exists.

A draft declaration, a copy, a merge and a drawback claim all write rows the desk then works from,
so each plan runs the write inside a savepoint and rolls it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlans:
    def test_the_four_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        assert any(
            p.name == "dry_run"
            for p in cast(click.Group, cli.commands["declaration"]).commands["create"].params
        )
        for name in ("clone", "merge"):
            assert any(
                p.name == "dry_run"
                for p in cast(click.Group, cli.commands["declaration"]).commands[name].params
            ), name
        assert any(
            p.name == "dry_run" for p in cast(click.Group, cli.commands["drawback"]).commands["open"].params
        )

    def test_a_planned_draft_leaves_the_book_empty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        planned = cli(
            "declaration",
            "create",
            "--number",
            "DECL-9",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--dry-run",
        )
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("declaration", "list").payload["rows"] == []

    def test_the_write_opens_it(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert cli("declaration", "show", "--declaration", number).code == 0

    def test_a_planned_clone_leaves_one_declaration(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        planned = cli(
            "declaration", "clone", number, "--number", "DECL-COPY", "--shipment", "SHP-1", "--dry-run"
        )
        assert planned.code == 0
        assert len(cli("declaration", "list").payload["rows"]) == 1

    def test_a_planned_claim_leaves_no_claim(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            lodged["total"],
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
        )
        assert paid.code == 0
        # The refund terms are a desk's own, and a claim at the default 0% is refused: set them
        # the way the desk does before it claims anything back.
        assert cli("config", "set-drawback", "--rate", "50%", "--window-days", "90").code == 0
        planned = cli("drawback", "open", "--assessment", lodged["assessment_id"], "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert cli("drawback", "list").payload["rows"] == []

    def test_the_plan_refuses_an_unpaid_claim_like_the_write(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        args = ("drawback", "open", "--assessment", lodged["assessment_id"])
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
