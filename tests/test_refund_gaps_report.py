"""Refund gaps: money on account nobody has claimed back."""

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


def _overpay(cli: Callable[..., CliResult], lodged: dict[str, str], extra: str = "20.00") -> None:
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


class TestRefundGaps:
    def test_no_credit_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "refund-gaps"))
        assert payload["rows"] == []
        assert payload["gap_total"] == "$0.00"

    def test_an_unclaimed_overpayment_is_a_gap(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _overpay(cli, lodged)
        payload = _json(cli("report", "refund-gaps"))
        assert payload["traders"] == 1
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["credit"] == "$20.00"
        assert row["claimed"] == "$0.00"
        assert row["gap"] == "$20.00"
        assert payload["gap_total"] == "$20.00"

    def test_a_claim_closes_the_gap_it_covers(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _overpay(cli, lodged)
        opened = cli(
            "payment",
            "refund-open",
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "20.00",
            "--reason",
            "paid twice",
        )
        assert opened.code == 0, opened.text
        payload = _json(cli("report", "refund-gaps"))
        assert payload["gap_total"] == "$0.00"
        assert payload["rows"] == []

    def test_a_withdrawn_claim_puts_the_gap_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _overpay(cli, lodged)
        opened = cli(
            "payment",
            "refund-open",
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "20.00",
            "--reason",
            "paid twice",
        )
        assert opened.code == 0, opened.text
        claim = str(opened.payload["claim"])
        assert cli("payment", "refund-withdraw", "--claim", claim, "--note", "carry it forward").code == 0
        payload = _json(cli("report", "refund-gaps"))
        assert payload["gap_total"] == "$20.00"
        assert payload["rows"][0]["claims"] == 0

    def test_the_traders_with_nothing_unclaimed_are_hidden_by_default(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        assert _json(cli("report", "refund-gaps"))["traders"] == 0
        shown = _json(cli("report", "refund-gaps", "--all-traders"))
        assert shown["traders"] == 2
        assert shown["gap_total"] == "$0.00"

    def test_the_largest_gap_comes_first(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        _overpay(cli, lodged)
        shipment = cli(
            "shipment",
            "add",
            "--reference",
            "SHP-2",
            "--trader",
            "BETA",
            "--mode",
            "sea",
            "--port",
            "ALEX",
            "--arrival",
            "2026-03-01T09:00:00Z",
        )
        assert shipment.code == 0, shipment.text
        paid = cli(
            "payment",
            "record",
            "--trader",
            "BETA",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
        )
        assert paid.code == 0, paid.text
        payload = _json(cli("report", "refund-gaps"))
        assert [row["trader"] for row in payload["rows"]] == ["BETA", "ACME"]
