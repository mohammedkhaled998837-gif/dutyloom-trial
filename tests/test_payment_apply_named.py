"""``payment apply``: naming the charge by its declaration, and seeing the balances first."""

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
        "--no-allocate",
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


class TestNamedCharge:
    def test_the_declaration_number_works_instead_of_the_assessment_id(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--amount",
                "100",
            )
        )
        assert payload["allocation"]

    def test_both_ways_of_naming_the_charge_at_once_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert (
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--assessment",
                "asm_1",
                "--amount",
                "100",
            ).code
            != 0
        )

    def test_naming_neither_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert cli("payment", "apply", "--payment", payment_id, "--amount", "100").code != 0


class TestPreview:
    def test_the_preview_says_what_is_left_after(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--amount",
                "100",
                "--dry-run",
            )
        )
        assert payload["outstanding_before"] == "$889.83"
        assert payload["outstanding_after"] == "$789.83"
        assert payload["settles"] is False

    def test_a_full_payment_says_it_settles(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--amount",
                "889.83",
                "--dry-run",
            )
        )
        assert payload["settles"] is True
        assert payload["unapplied_after"] == "$0.00"

    def test_the_preview_writes_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        _json(
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--amount",
                "100",
                "--dry-run",
            )
        )
        shown = _json(cli("payment", "show", "--payment", payment_id))["rows"][0]
        assert shown["allocations"] == []

    def test_more_than_the_charge_owes_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        assert (
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--amount",
                "5000",
                "--dry-run",
            ).code
            != 0
        )

    def test_more_than_the_payment_holds_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "50.00", "TRX-2")
        assert (
            cli(
                "payment",
                "apply",
                "--payment",
                payment_id,
                "--declaration",
                "DECL-1",
                "--amount",
                "60",
                "--dry-run",
            ).code
            != 0
        )
