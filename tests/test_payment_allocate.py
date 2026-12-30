"""Spreading a payment's free money across the charges it answers.

A payment can carry unallocated money: it was recorded without allocation, or the
declaration it settled was voided. Leaving it on the payment means the ageing
report chases charges the money in hand already answers.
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


def _declare(cli: Callable[..., CliResult], number: str) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0


def _payment(cli: Callable[..., CliResult], amount: str, *, no_allocate: bool = True) -> str:
    argv = [
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    ]
    if no_allocate:
        argv.append("--no-allocate")
    payload = _json(cli(*argv))
    return str(payload["payment"]["id"])


class TestAllocate:
    def test_the_credit_settles_the_oldest_charge_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _declare(cli, "DECL-2")
        payment_id = _payment(cli, "20.00")
        payload = _json(cli("payment", "allocate", "--payment", payment_id))
        assert payload["unallocated"] == "$0.00"
        allocations = payload["rows"]
        assert allocations[0]["declaration"] == "DECL-1"

    def test_the_money_lands_on_the_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, "20.00")
        assert cli("payment", "allocate", "--payment", payment_id).code == 0
        shown = _json(cli("payment", "show", "--payment", payment_id))
        assert shown["rows"][0]["unallocated"] == "$0.00"
        assert shown["rows"][0]["allocations"]

    def test_a_charge_covered_in_full_is_settled(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "allocate", "--payment", payment_id))
        assert payload["unallocated"] == "$0.00"
        declaration = _json(cli("declaration", "show", "--declaration", "DECL-1"))
        assert declaration["rows"][0]["state"] == "paid"

    def test_extra_money_stays_as_credit(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        cents = round(float(lodged["total"].lstrip("$")) * 100) + 5000
        payment_id = _payment(cli, f"{cents / 100:.2f}")
        payload = _json(cli("payment", "allocate", "--payment", payment_id))
        assert payload["unallocated"] == "$50.00"

    def test_nothing_left_to_allocate_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, lodged["total"].lstrip("$"), no_allocate=False)
        assert cli("payment", "allocate", "--payment", payment_id).code != 0

    def test_a_reversed_payment_allocates_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, "20.00")
        assert (
            cli("payment", "reverse", "--payment", payment_id, "--reason", "returned by the bank").code == 0
        )
        assert cli("payment", "allocate", "--payment", payment_id).code != 0

    def test_an_unknown_payment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "allocate", "--payment", "pay-NOPE").code != 0
