"""Reopening a withdrawn refund claim.

A claim is withdrawn because something was missing and the missing thing does
arrive. Reopening it keeps one claim against one overpayment; opening a second
would leave the first reading as taken back for ever.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _claim(cli: Callable[..., CliResult], lodged: dict[str, str], amount: str = "20.00") -> str:
    cents = round(float(lodged["total"].lstrip("$")) * 100) + round(float(amount) * 100)
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        f"{cents / 100:.2f}",
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text
    opened = cli(
        "payment",
        "refund-open",
        "--assessment",
        lodged["assessment_id"],
        "--amount",
        amount,
        "--reason",
        "paid twice by mistake",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["claim"])


def _withdrawn(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    claim = _claim(cli, lodged)
    assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "receipt not to hand").code == 0
    return claim


class TestReopen:
    def test_a_withdrawn_claim_goes_back_to_open(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        reopened = _json(cli("payment", "refund-reopen", "--claim", claim, "--note", "receipt arrived"))
        assert reopened["state"] == "open"

    def test_the_claim_keeps_its_amount(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _withdrawn(cli, lodged)
        reopened = _json(cli("payment", "refund-reopen", "--claim", claim, "--note", "receipt arrived"))
        assert reopened["amount"] == "$20.00"

    def test_a_reopened_claim_can_be_submitted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        assert cli("payment", "refund-reopen", "--claim", claim, "--note", "receipt arrived").code == 0
        assert cli("payment", "refund-submit", "--claim", claim).code == 0

    def test_a_reopened_claim_is_withdrawable_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        assert cli("payment", "refund-reopen", "--claim", claim, "--note", "receipt arrived").code == 0
        payload = _json(cli("payment", "refund-show", "--claim", claim))
        assert payload["can_withdraw"] is True

    def test_the_reopening_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        assert cli("payment", "refund-reopen", "--claim", claim, "--note", "receipt arrived").code == 0
        payload = _json(cli("audit", "list", "--entity", "refund_claim"))
        actions = [row["action"] for row in payload["rows"]]
        assert actions.count("open") >= 2


class TestRefusals:
    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _withdrawn(cli, lodged)
        assert cli("payment", "refund-reopen", "--claim", claim, "--note", "  ").code != 0

    def test_a_paid_claim_does_not_reopen(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert cli("payment", "refund-decide", "--claim", claim, "--approve").code == 0
        assert cli("payment", "refund-pay", "--claim", claim, "--reference", "PAY-1").code == 0
        assert cli("payment", "refund-reopen", "--claim", claim, "--note", "again").code != 0

    def test_an_open_claim_is_not_reopened(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-reopen", "--claim", claim, "--note", "again").code != 0

    def test_an_unknown_claim_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("payment", "refund-reopen", "--claim", "rfc-NOPE", "--note", "x").code != 0
