"""Where one payment's money went, in order.

Money moves more often than a payment row shows: it is allocated to a charge,
taken off it again, and sometimes reversed.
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


def _payment(cli: Callable[..., CliResult], amount: str = "100.00", *, no_allocate: bool = False) -> str:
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
    return str(_json(cli(*argv))["payment"]["id"])


class TestHistory:
    def test_a_fresh_payment_reads_its_amount(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, "100.00", no_allocate=True)
        payload = _json(cli("payment", "history", "--payment", payment_id))
        assert payload["amount"] == "$100.00"
        assert payload["trader"] == "ACME"
        assert payload["reversed"] is False

    def test_the_unallocated_part_is_shown(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, "100.00", no_allocate=True)
        assert _json(cli("payment", "history", "--payment", payment_id))["unallocated"] == "$100.00"

    def test_an_allocation_appears_with_its_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "history", "--payment", payment_id))
        allocations = payload["allocations"]
        assert len(allocations) == 1
        assert allocations[0]["assessment_id"] == lodged["assessment_id"]

    def test_the_events_are_in_order(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "history", "--payment", payment_id))
        times = [event["at"] for event in payload["events"]]
        assert times == sorted(times)
        assert payload["event_count"] == len(payload["events"])

    def test_a_reversal_shows(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payment_id = _payment(cli, "100.00", no_allocate=True)
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "bank returned it").code == 0
        payload = _json(cli("payment", "history", "--payment", payment_id))
        assert payload["reversed"] is True
        assert payload["events"]

    def test_the_limit_caps_the_events(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _payment(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("payment", "history", "--payment", payment_id, "--limit", "1"))
        assert len(payload["events"]) == 1

    def test_an_unknown_payment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "history", "--payment", "pay-NOPE").code != 0
