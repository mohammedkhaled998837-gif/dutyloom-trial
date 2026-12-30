"""Correcting a refund claim's amount while it is still open.

A claim is written from a first reading of the file and the figure is often wrong.
Leaving it wrong means submitting a number the authority will bounce, or giving
back less than the trader is owed.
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
    cents = round(float(lodged["total"].lstrip("$")) * 100) + 2000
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


def _amend(cli: Callable[..., CliResult], claim: str, amount: str = "15.00") -> CliResult:
    return cli(
        "payment", "refund-amend", "--claim", claim, "--amount", amount, "--note", "receipt came in lower"
    )


class TestAmend:
    def test_the_amount_changes(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        amended = _json(_amend(cli, claim))
        assert amended["amount"] == "$15.00"

    def test_the_claim_stays_open(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        assert _amend(cli, claim).code == 0
        assert _json(cli("payment", "refund-show", "--claim", claim))["state"] == "open"

    def test_the_amount_can_be_raised_up_to_the_overpayment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert _json(_amend(cli, claim, "20.00"))["amount"] == "$20.00"

    def test_the_correction_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert _amend(cli, claim).code == 0
        payload = _json(cli("audit", "list", "--entity", "refund_claim"))
        assert any(row["action"] == "amend" for row in payload["rows"])

    def test_a_corrected_claim_can_be_submitted(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert _amend(cli, claim).code == 0
        assert cli("payment", "refund-submit", "--claim", claim).code == 0


class TestRefusals:
    def test_a_note_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-amend", "--claim", claim, "--amount", "15", "--note", " ").code != 0

    def test_more_than_the_overpayment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert _amend(cli, claim, "500.00").code != 0
        assert _json(cli("payment", "refund-show", "--claim", claim))["amount"] == "$20.00"

    def test_a_zero_amount_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        assert _amend(cli, claim, "0").code != 0

    def test_a_submitted_claim_cannot_be_amended(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert _amend(cli, claim).code != 0

    def test_a_withdrawn_claim_cannot_be_amended(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "not yet").code == 0
        assert _amend(cli, claim).code != 0

    def test_an_unknown_claim_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _amend(cli, "rfc-NOPE").code != 0
