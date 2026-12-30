"""A drawback claim can be moved on paper before it moves.

Approving or paying a claim moves money the state will not take back, so every state move and the
amendment run the same service call inside a savepoint and roll it back.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

import click
import pytest

from tests.conftest import CliResult


@pytest.fixture
def claim(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    """A draft claim against the lodged assessment, which has to be paid first."""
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
    # A claim at the default 0% refunds nothing and would occupy the assessment, so the terms are
    # set first, the way a desk sets them before it claims anything back.
    assert cli("config", "set-drawback", "--rate", "50%", "--window-days", "90").code == 0
    payload = cli("drawback", "open", "--assessment", lodged["assessment_id"]).payload
    assert payload is not None
    return str(payload["claim"])


class TestThePlans:
    def test_every_moving_command_offers_one(self) -> None:
        from dutyloom.cli.app import cli

        commands = cast(click.Group, cli.commands["drawback"]).commands
        for name in ("submit", "approve", "reject", "pay", "withdraw", "amend", "reopen"):
            assert any(param.name == "dry_run" for param in commands[name].params), name

    def test_a_planned_submit_leaves_the_claim_a_draft(
        self, cli: Callable[..., CliResult], claim: str
    ) -> None:
        planned = cli("drawback", "submit", "--claim", claim, "--dry-run")
        assert planned.code == 0
        assert planned.payload["rows"][0]["dry_run"] is True
        assert cli("drawback", "show", "--claim", claim).payload["rows"][0]["state"] == "draft"

    def test_the_write_submits_it(self, cli: Callable[..., CliResult], claim: str) -> None:
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "show", "--claim", claim).payload["rows"][0]["state"] == "submitted"

    def test_a_planned_amend_leaves_the_reference_alone(
        self, cli: Callable[..., CliResult], claim: str
    ) -> None:
        planned = cli("drawback", "amend", "--claim", claim, "--export-reference", "EXP-9", "--dry-run")
        assert planned.code == 0
        assert cli("drawback", "show", "--claim", claim).payload["rows"][0]["export_reference"] is None

    def test_the_plan_refuses_a_paid_claim_like_the_write(
        self, cli: Callable[..., CliResult], claim: str
    ) -> None:
        for step in ("submit", "approve", "pay"):
            assert cli("drawback", step, "--claim", claim).code == 0
        planned = cli("drawback", "withdraw", "--claim", claim, "--dry-run")
        written = cli("drawback", "withdraw", "--claim", claim)
        assert planned.code == written.code == 2
