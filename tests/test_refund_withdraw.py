"""``refund-withdraw`` and ``refund-show``: taking a claim back and reading one claim."""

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


def _overpaid(cli: Callable[..., CliResult], lodged: dict[str, str], extra: str = "20.00") -> None:
    cents = round(float(lodged["total"].lstrip("$")) * 100) + round(float(extra) * 100)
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


def _claim(cli: Callable[..., CliResult], lodged: dict[str, str], amount: str = "20.00") -> str:
    _overpaid(cli, lodged)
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


class TestShowRefund:
    def test_a_claim_shows_the_money_behind_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        payload = _json(cli("payment", "refund-show", "--claim", claim))
        assert payload["state"] == "open"
        assert payload["declaration"] == "DECL-1"
        assert payload["trader"] == "ACME"
        assert payload["amount"] == "$20.00"
        assert payload["overpaid"] == "$20.00"
        assert payload["claimed"] == "$20.00"
        assert payload["uncovered"] == "$0.00"
        assert payload["can_withdraw"] is True

    def test_a_decided_claim_cannot_be_withdrawn(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert cli("payment", "refund-decide", "--claim", claim, "--approve").code == 0
        payload = _json(cli("payment", "refund-show", "--claim", claim))
        assert payload["state"] == "approved"
        assert payload["can_withdraw"] is False

    def test_an_unknown_claim_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "refund-show", "--claim", "rfc-NOPE").code != 0


class TestWithdraw:
    def test_an_open_claim_can_be_taken_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        withdrawn = _json(
            cli("payment", "refund-withdraw", "--claim", claim, "--note", "trader will carry it forward")
        )
        assert withdrawn["state"] == "withdrawn"
        assert withdrawn["decision_note"] == "trader will carry it forward"

    def test_a_submitted_claim_can_be_taken_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert (
            _json(cli("payment", "refund-withdraw", "--claim", claim, "--note", "sent by mistake"))["state"]
            == "withdrawn"
        )

    def test_a_paid_claim_cannot_be_taken_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert cli("payment", "refund-decide", "--claim", claim, "--approve").code == 0
        assert cli("payment", "refund-pay", "--claim", claim, "--reference", "PAY-1").code == 0
        assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "too late").code != 0

    def test_a_note_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "  ").code != 0

    def test_a_withdrawn_claim_leaves_the_open_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert _json(cli("payment", "refund-list"))["claims"] == 1
        assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "not needed").code == 0
        assert _json(cli("payment", "refund-list"))["claims"] == 0

    def test_a_withdrawn_claim_is_not_counted_as_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "not needed").code == 0
        payload = _json(cli("report", "refunds"))
        buckets = {row["state"]: row["count"] for row in payload["states"]}  # type: ignore[index,union-attr]
        assert buckets["withdrawn"] == 1
        assert buckets["rejected"] == 0
        assert payload["open_count"] == 0
