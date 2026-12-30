"""Reversing a payment the bank returned."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _pay(cli: Callable[..., CliResult], amount: str, reference: str = "CHQ-1") -> str:
    result = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "cheque",
        "--received-at",
        "2026-03-02T10:00:00Z",
        "--reference",
        reference,
    )
    assert result.code == 0, result.text
    assert result.payload is not None
    payment = result.payload["payment"]
    assert isinstance(payment, dict)
    return str(payment["id"])


class TestReverse:
    def test_a_reversal_marks_the_payment_and_keeps_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, lodged["total"])
        result = cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced")
        assert result.code == 0, result.text
        assert result.payload is not None
        row = result.payload["rows"][0]
        assert row["reversed_at"] is not None
        assert row["reversal_reason"] == "cheque bounced"

    def test_the_declaration_goes_back_to_owing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, lodged["total"])
        assert cli("declaration", "show", "--declaration", "DECL-1").first()["state"] == "paid"
        cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced")
        assert cli("declaration", "show", "--declaration", "DECL-1").first()["state"] == "assessed"

    def test_the_aging_report_sees_the_money_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, lodged["total"])
        before = cli("report", "aging").payload
        assert before is not None
        assert before["total_outstanding"] == "$0.00"
        cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced")
        after = cli("report", "aging").payload
        assert after is not None
        assert after["total_outstanding"] != "$0.00"

    def test_a_second_reversal_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, lodged["total"])
        cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced")
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "again").code == 2

    def test_an_empty_reason_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, lodged["total"])
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "   ").code == 2

    def test_a_released_declaration_is_never_unpaid(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, lodged["total"])
        assert cli("declaration", "release", "--declaration", "DECL-1").code == 0
        result = cli("payment", "reverse", "--payment", payment_id, "--reason", "cheque bounced")
        assert result.code == 2
        assert cli("declaration", "show", "--declaration", "DECL-1").first()["state"] == "released"

    def test_an_unknown_payment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "reverse", "--payment", "pay_nope", "--reason", "x").code == 2
