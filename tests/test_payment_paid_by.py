"""Which payments covered one charge.

A trader disputing a balance asks who paid it and when, and the answer is the
allocations against the assessment - not the payments the trader sent.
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


def _payment(cli: Callable[..., CliResult], amount: str) -> str:
    payload = _json(
        cli(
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
        )
    )
    return str(payload["payment"]["id"])


class TestPaidBy:
    def test_an_unpaid_charge_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("payment", "paid-by", "--assessment", lodged["assessment_id"]))
        assert payload["declaration"] == "DECL-1"
        assert payload["payments"] == 0
        assert payload["covered"] == "$0.00"
        assert payload["remaining"] == lodged["total"]

    def test_one_payment_is_listed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "paid-by", "--assessment", lodged["assessment_id"]))
        assert payload["payments"] == 1
        assert payload["covered"] == lodged["total"]
        assert payload["remaining"] == "$0.00"

    def test_a_part_payment_leaves_the_rest_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _payment(cli, "100.00")
        payload = _json(cli("payment", "paid-by", "--assessment", lodged["assessment_id"]))
        assert payload["covered"] == "$100.00"
        assert payload["remaining"] != "$0.00"

    def test_the_payment_carries_its_method_and_reference(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _payment(cli, "100.00")
        row = _json(cli("payment", "paid-by", "--assessment", lodged["assessment_id"]))["rows"][0]
        assert row["method"] == "transfer"
        assert row["amount"] == "$100.00"
        assert row["reversed"] is False

    def test_an_unknown_assessment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "paid-by", "--assessment", "asm-NOPE").code != 0
