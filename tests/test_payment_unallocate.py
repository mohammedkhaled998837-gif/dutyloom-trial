"""``payment unallocate``: money taken off a charge it was not meant to settle."""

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


def _pay(cli: Callable[..., CliResult], amount: str, reference: str) -> str:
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
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


def _allocations(cli: Callable[..., CliResult], payment_id: str) -> list[dict[str, object]]:
    shown = _json(cli("payment", "show", "--payment", payment_id))["rows"][0]
    return list(shown["allocations"])


class TestUnallocate:
    def test_the_money_comes_back_to_the_payment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--reason",
                "wrong file",
            )
        )
        assert payload["unapplied"] == "$889.83"
        assert payload["declaration"] == "DECL-1"

    def test_the_charge_is_outstanding_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--reason",
                "wrong file",
            )
        )
        assert payload["outstanding"] == "$889.83"

    def test_the_allocation_row_is_gone(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert _allocations(cli, payment_id) != []
        _json(
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--reason",
                "wrong file",
            )
        )
        assert _allocations(cli, payment_id) == []

    def test_the_payment_itself_stays(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        _json(
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--reason",
                "wrong file",
            )
        )
        shown = _json(cli("payment", "show", "--payment", payment_id))["rows"][0]
        assert shown["reversed_at"] is None
        assert shown["amount"] == "$889.83"

    def test_the_allocation_id_works_too(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        allocation_id = str(_allocations(cli, payment_id)[0]["id"])
        payload = _json(
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--allocation",
                allocation_id,
                "--reason",
                "wrong file",
            )
        )
        assert payload["unapplied"] == "$889.83"


class TestRefusals:
    def test_a_missing_reason_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert cli("payment", "unallocate", "--payment", payment_id, "--declaration", "DECL-1").code != 0

    def test_naming_neither_charge_nor_allocation_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert cli("payment", "unallocate", "--payment", payment_id, "--reason", "x").code != 0

    def test_a_charge_the_payment_never_paid_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "100.00",
            "--method",
            "transfer",
            "--reference",
            "TRX-2",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
            "--no-allocate",
        )
        assert paid.code == 0, paid.text
        assert paid.payload is not None
        payment_id = str(paid.payload["payment"]["id"])
        assert (
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--reason",
                "x",
            ).code
            != 0
        )

    def test_an_unknown_allocation_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert (
            cli(
                "payment",
                "unallocate",
                "--payment",
                payment_id,
                "--allocation",
                "alloc_nope",
                "--reason",
                "x",
            ).code
            != 0
        )
