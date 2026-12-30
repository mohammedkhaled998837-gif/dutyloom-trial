"""A refund claim is opened, decided and paid, and refuses the steps out of order.

Money going back to a client is the one movement the desk cannot undo, so the order of the steps is
the safety: nothing is paid before it is decided, and nothing is decided twice.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult


@pytest.fixture
def claim(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    """An open refund claim on a charge that was paid twice over."""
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
    again = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        "10.00",
        "--method",
        "transfer",
        "--received-at",
        "2026-03-06T10:00:00Z",
        "--no-allocate",
    )
    assert again.code == 0
    opened = cli(
        "payment",
        "refund-open",
        "--assessment",
        lodged["assessment_id"],
        "--amount",
        "5.00",
        "--reason",
        "overpaid",
    )
    assert opened.code == 0, opened.text
    payload = opened.payload
    assert payload is not None
    return str(payload["rows"][0]["id"])


class TestTheClaim:
    def test_it_is_not_paid_before_it_is_decided(self, cli: Callable[..., CliResult], claim: str) -> None:
        assert cli("payment", "refund-pay", "--claim", claim, "--reference", "RF-1").code == 2

    def test_the_order_is_submit_then_decide_then_pay(
        self, cli: Callable[..., CliResult], claim: str
    ) -> None:
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert cli("payment", "refund-decide", "--claim", claim, "--approve").code == 0
        assert cli("payment", "refund-pay", "--claim", claim, "--reference", "RF-1").code == 0

    def test_a_decided_claim_is_not_amended(self, cli: Callable[..., CliResult], claim: str) -> None:
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert cli("payment", "refund-decide", "--claim", claim, "--approve").code == 0
        assert (
            cli("payment", "refund-amend", "--claim", claim, "--amount", "1.00", "--reason", "less").code == 2
        )
