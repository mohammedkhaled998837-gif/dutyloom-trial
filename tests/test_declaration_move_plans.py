"""Every move a declaration makes can be seen before it is made.

`hold`, `clear`, `release` and `void` each write a state and each had no way to look first. All
four run their own service call through `cli.common.plan_or_apply`, which is the write inside a
savepoint when the caller asked to see it - one shape, not four.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click

from tests.conftest import CliResult
from tests.factories import Factories


class TestThePlans:
    def test_the_four_moves_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["declaration"]).commands
        for name in ("hold", "clear", "release", "void"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_hold_plan_leaves_the_declaration_alone(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        planned = cli("declaration", "hold", "--declaration", number, "--reason", "inspection", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        shown = cli("declaration", "show", "--declaration", number).payload
        assert shown["rows"][0]["state"] != "on_hold"

    def test_a_hold_without_a_reason_is_refused_by_the_plan_too(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        planned = cli("declaration", "hold", "--declaration", number, "--reason", " ", "--dry-run")
        written = cli("declaration", "hold", "--declaration", number, "--reason", " ")
        assert planned.code == written.code == 2

    def test_a_void_plan_leaves_the_declaration_lodged(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        planned = cli("declaration", "void", "--declaration", number, "--reason", "raised twice", "--dry-run")
        assert planned.code == 0
        shown = cli("declaration", "show", "--declaration", number).payload
        assert shown["rows"][0]["state"] == "assessed"


class TestOneShape:
    """Every plan in the command layer is the same helper, not a copied block."""

    def test_only_the_helper_opens_a_savepoint(self) -> None:
        from pathlib import Path

        commands = Path(__file__).resolve().parents[1] / "src" / "dutyloom" / "cli" / "commands"
        offenders = [path.name for path in commands.glob("*.py") if "session.savepoint()" in path.read_text()]
        # The write-off plan reports an amount above the balance rather than raising it, so it keeps
        # its own block; the imports used to, and now ask the helper like everything else.
        assert offenders == ["declaration_money.py"], offenders
