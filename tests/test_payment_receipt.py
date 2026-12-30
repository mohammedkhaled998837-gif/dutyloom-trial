"""The receipt a trader is given for a payment.

The internal view of a payment names the assessments it touched; a receipt names the
declarations, because that is the paper the trader has.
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


def _pay(cli: Callable[..., CliResult], amount: str, *extra: str) -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--reference",
        "TRX-77",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
        *extra,
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


class TestReceipt:
    def test_the_receipt_names_the_payer_and_the_amount(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00", "--no-allocate")
        payload = _json(cli("payment", "receipt", "--payment", payment_id))
        assert payload["trader"] == "ACME"
        assert payload["amount"] == "$100.00"
        assert payload["method"] == "transfer"
        assert payload["reference"] == "TRX-77"

    def test_money_that_settled_nothing_is_shown_as_unapplied(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00", "--no-allocate")
        payload = _json(cli("payment", "receipt", "--payment", payment_id))
        assert payload["applied"] == "$0.00"
        assert payload["unapplied"] == "$100.00"
        assert payload["rows"] == []

    def test_a_settled_declaration_is_named_on_the_receipt(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "250.00", "--no-allocate")
        assert cli("payment", "allocate", "--payment", payment_id).code == 0
        payload = _json(cli("payment", "receipt", "--payment", payment_id))
        assert payload["rows"][0]["declaration"] == "DECL-1"
        assert payload["rows"][0]["amount"] == "$250.00"
        assert payload["settled"] == 1

    def test_a_reversed_payment_says_so(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payment_id = _pay(cli, "100.00", "--no-allocate")
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "wrong payer").code == 0
        payload = _json(cli("payment", "receipt", "--payment", payment_id))
        assert payload["reversed"] is True
        assert payload["reversal_reason"] == "wrong payer"
        assert payload["unapplied"] == "$0.00"

    def test_a_traders_receipts_list_what_is_still_in_hand(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "--no-allocate")
        _pay(cli, "50.00", "--no-allocate")
        payload = _json(cli("payment", "receipts", "--trader", "ACME"))
        assert payload["receipts"] == 2
        assert payload["unapplied"] == "$150.00"

    def test_an_unknown_payment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "receipt", "--payment", "pay-NOPE").code != 0
