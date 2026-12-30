"""A drawback claim moves from draft to paid, and refuses the moves it should not take.

The claim is money the authority owes the trader back, so every state it can reach is checked here
along with the two moves it must refuse.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult


@pytest.fixture
def claim(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    """A draft claim against a paid assessment."""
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


def _state(cli: Callable[..., CliResult], claim: str) -> str:
    return str(cli("drawback", "show", "--claim", claim).payload["rows"][0]["state"])


class TestTheClaim:
    def test_it_walks_from_draft_to_paid(self, cli: Callable[..., CliResult], claim: str) -> None:
        for step, state in (
            ("submit", "submitted"),
            ("approve", "approved"),
            ("pay", "paid"),
        ):
            assert cli("drawback", step, "--claim", claim).code == 0, step
            assert _state(cli, claim) == state

    def test_a_paid_claim_is_not_withdrawn(self, cli: Callable[..., CliResult], claim: str) -> None:
        for step in ("submit", "approve", "pay"):
            assert cli("drawback", step, "--claim", claim).code == 0
        assert cli("drawback", "withdraw", "--claim", claim).code == 2
        assert _state(cli, claim) == "paid"

    def test_a_rejected_claim_is_not_paid(self, cli: Callable[..., CliResult], claim: str) -> None:
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "reject", "--claim", claim).code == 0
        assert cli("drawback", "pay", "--claim", claim).code == 2

    def test_a_withdrawn_claim_can_be_reopened(self, cli: Callable[..., CliResult], claim: str) -> None:
        assert cli("drawback", "withdraw", "--claim", claim).code == 0
        assert _state(cli, claim) == "withdrawn"
        assert cli("drawback", "reopen", "--claim", claim).code == 0
        assert _state(cli, claim) == "draft"
