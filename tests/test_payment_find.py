"""Finding a payment by whatever the bank or the trader is holding.

The bank quotes a reference, the trader quotes an amount and a day, and neither has the payment
id this program minted.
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


def _pay(cli: Callable[..., CliResult], amount: str, reference: str, *extra: str) -> str:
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
        reference,
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
        *extra,
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


class TestFind:
    def test_a_reference_finds_the_payment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-77", "--no-allocate")
        payload = _json(cli("payment", "find", "--reference", "TRX-77"))
        assert payload["found"] == 1
        assert payload["rows"][0]["reference"] == "TRX-77"

    def test_part_of_a_reference_is_enough(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-7701", "--no-allocate")
        assert _json(cli("payment", "find", "--reference", "7701"))["found"] == 1

    def test_an_amount_finds_the_payment(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _pay(cli, "100.00", "TRX-1", "--no-allocate")
        _pay(cli, "250.00", "TRX-2", "--no-allocate")
        payload = _json(cli("payment", "find", "--amount", "250"))
        assert payload["found"] == 1
        assert payload["rows"][0]["amount"] == "$250.00"

    def test_the_row_says_what_is_still_unapplied(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-1", "--no-allocate")
        row = _json(cli("payment", "find", "--reference", "TRX-1"))["rows"][0]
        assert row["unapplied"] == "$100.00"
        assert row["allocations"] == 0

    def test_unapplied_only_leaves_settled_money_out(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "889.83", "TRX-1")
        assert _json(cli("payment", "find", "--trader", "ACME", "--unapplied-only"))["found"] == 0

    def test_a_day_range_narrows_the_search(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-1", "--no-allocate")
        now = datetime.now(tz=UTC).isoformat()
        assert _json(cli("payment", "find", "--trader", "ACME", "--since", now))["found"] == 1

    def test_nothing_found_is_an_answer(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("payment", "find", "--reference", "NOPE"))
        assert payload["found"] == 0


class TestRefusals:
    def test_a_search_with_nothing_to_search_for_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "find").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "find", "--trader", "NOPE").code != 0
