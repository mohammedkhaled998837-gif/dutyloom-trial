"""A note and a reopening can be read before they land.

The trail is what the desk shows when the client argues about how a dispute ended, so a note that
was only planned must not appear in it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click
import pytest

from tests.conftest import CliResult
from tests.factories import Factories


@pytest.fixture
def dispute(cli: Callable[..., CliResult], make: Factories) -> str:
    """An open dispute on a lodged declaration."""
    number = make.lodged()
    payload = cli("dispute", "open", "--declaration", number, "--reason", "misclassified").payload
    assert payload is not None
    return str(payload["rows"][0]["id"])


class TestThePlans:
    def test_the_two_commands_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["dispute"]).commands
        for name in ("note", "reopen"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_note_stays_out_of_the_trail(self, cli: Callable[..., CliResult], dispute: str) -> None:
        planned = cli("dispute", "note", "--dispute", dispute, "--text", "letter sent", "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        trail = cli("dispute", "trail", "--dispute", dispute).payload
        assert "letter sent" not in str(trail)

    def test_the_write_puts_it_in_the_trail(self, cli: Callable[..., CliResult], dispute: str) -> None:
        assert cli("dispute", "note", "--dispute", dispute, "--text", "letter sent").code == 0
        trail = cli("dispute", "trail", "--dispute", dispute).payload
        assert "letter sent" in str(trail)

    def test_the_plan_refuses_a_closed_dispute_like_the_write(
        self, cli: Callable[..., CliResult], dispute: str
    ) -> None:
        assert (
            cli(
                "dispute",
                "settle",
                "--dispute",
                dispute,
                "--resolution",
                "client was right",
                "--withdrawn",
            ).code
            == 0
        )
        args = ("dispute", "note", "--dispute", dispute, "--text", "late letter")
        planned = cli(*args, "--dry-run")
        written = cli(*args)
        assert planned.code == written.code == 2
