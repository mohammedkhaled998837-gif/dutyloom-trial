"""``shipment reschedule``: moving an arrival date when the vessel is late."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestReschedule:
    def test_the_arrival_moves(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        moved = _json(cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-08T09:00:00+00:00"))
        assert moved["arrival_at"] == "2026-03-08T09:00:00+00:00"
        shown = _json(cli("shipment", "show", "SHP-1"))["rows"][0]
        assert shown["arrival_at"] == "2026-03-08T09:00:00+00:00"

    def test_the_rest_of_the_shipment_is_untouched(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = _json(cli("shipment", "show", "SHP-1"))["rows"][0]
        moved = _json(cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-10T09:00:00+00:00"))
        assert moved["reference"] == before["reference"]
        assert moved["port_code"] == before["port_code"]
        assert moved["status"] == before["status"]

    def test_the_same_arrival_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-01T09:00:00Z")
        assert result.code != 0

    def test_an_arrived_shipment_cannot_be_moved(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        result = cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-20T09:00:00+00:00")
        assert result.code != 0
        shown = _json(cli("shipment", "show", "SHP-1"))["rows"][0]
        assert shown["arrival_at"] == "2026-03-01T09:00:00+00:00"

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "reschedule", "SHP-NOPE", "--arrival", "2026-03-08T09:00:00+00:00").code != 0

    def test_a_bad_instant_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("shipment", "reschedule", "SHP-1", "--arrival", "next tuesday").code != 0

    def test_the_reschedule_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        moved = _json(cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-12T09:00:00+00:00"))
        rows = _json(cli("audit", "list", "--entity", "shipment"))["rows"]
        assert any(row["action"] == "reschedule" and row["entity_id"] == moved["id"] for row in rows)

    def test_a_late_vessel_can_be_moved_twice(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-08T09:00:00+00:00").code == 0
        twice = _json(cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-15T09:00:00+00:00"))
        assert twice["arrival_at"] == "2026-03-15T09:00:00+00:00"

    def test_the_declarations_against_it_stay(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-03-09T09:00:00+00:00").code == 0
        shown = _json(cli("shipment", "show", "SHP-1"))["rows"][0]
        assert [row["number"] for row in shown["declarations"]] == ["DECL-1"]

    def test_a_rescheduled_shipment_keeps_its_status(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = _json(cli("shipment", "show", "SHP-1"))["rows"][0]["status"]
        moved = _json(cli("shipment", "reschedule", "SHP-1", "--arrival", "2026-04-01T09:00:00+00:00"))
        assert moved["status"] == before


def _future_shipment(cli: Callable[..., CliResult], days: int = 10) -> str:
    from datetime import datetime, timedelta

    from dutyloom.clock import UTC

    arrival = (datetime.now(tz=UTC) + timedelta(days=days)).isoformat()
    added = cli(
        "shipment",
        "add",
        "--reference",
        "SHP-SOON",
        "--trader",
        "ACME",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        arrival,
    )
    assert added.code == 0, added.text
    return "SHP-SOON"


class TestDueWithin:
    def test_a_shipment_due_soon_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _future_shipment(cli)
        payload = _json(cli("shipment", "list", "--due-within", "30"))
        assert payload["count"] == 1
        assert payload["rows"][0]["reference"] == "SHP-SOON"
        assert payload["rows"][0]["days_to_arrival"] == 10

    def test_a_window_that_excludes_it_lists_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _future_shipment(cli, days=40)
        payload = _json(cli("shipment", "list", "--due-within", "5"))
        assert payload["count"] == 0

    def test_an_arrived_shipment_is_not_due(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _future_shipment(cli)
        assert cli("shipment", "arrive", "SHP-SOON").code == 0
        payload = _json(cli("shipment", "list", "--due-within", "30"))
        assert payload["count"] == 0

    def test_the_plain_list_carries_the_days_to_arrival(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _future_shipment(cli)
        payload = _json(cli("shipment", "list"))
        assert payload["rows"][0]["days_to_arrival"] == 10
