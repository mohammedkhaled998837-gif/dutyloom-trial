"""Everything that happened to one consignment.

The row shows where a shipment stands; the trail shows the moves, which is what a
demurrage argument turns on.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestHistory:
    def test_a_fresh_consignment_reads_its_arrival(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "history", "SHP-1"))
        assert payload["shipment"] == "SHP-1"
        assert payload["status"] == "expected"
        assert payload["trader"] == "ACME"
        assert payload["arrival_at"].startswith("2026-03-01")

    def test_a_reschedule_shows_in_the_events(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-08T09:00:00Z").code == 0
        payload = _json(cli("shipment", "history", "SHP-1"))
        assert payload["arrival_at"].startswith("2026-03-08")
        assert payload["events"]

    def test_an_arrival_changes_the_status(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        payload = _json(cli("shipment", "history", "SHP-1"))
        assert payload["status"] == "arrived"

    def test_a_cancellation_shows_with_its_time(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "cancel", "SHP-1", "--reason", "order cancelled").code == 0
        payload = _json(cli("shipment", "history", "SHP-1"))
        assert payload["status"] == "cancelled"
        assert payload["cancelled_at"] is not None

    def test_the_declarations_are_listed(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("shipment", "history", "SHP-1"))
        numbers = [row["number"] for row in payload["declarations"]]
        assert numbers == ["DECL-1"]

    def test_the_events_are_in_order(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        payload = _json(cli("shipment", "history", "SHP-1"))
        times = [event["at"] for event in payload["events"]]
        assert times == sorted(times)
        assert payload["event_count"] == len(payload["events"])

    def test_the_limit_caps_the_events(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        payload = _json(cli("shipment", "history", "SHP-1", "--limit", "1"))
        assert len(payload["events"]) == 1

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "history", "NOPE").code != 0
