"""Putting a closed consignment back in the book, and the end-of-day closeout list.

Closing a shipment is a statement that it is finished, and a statement made too early leaves
nothing else in the book asking about it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _arrived_and_closed(cli: Callable[..., CliResult]) -> None:
    assert cli("shipment", "arrive", "SHP-1").code == 0
    assert cli("shipment", "close", "SHP-1").code == 0


class TestReopen:
    def test_a_closed_shipment_comes_back_arrived(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrived_and_closed(cli)
        payload = _json(cli("shipment", "reopen", "SHP-1", "--reason", "a declaration was missed"))
        assert payload["status"] == "arrived"

    def test_a_reopened_shipment_can_be_closed_again(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrived_and_closed(cli)
        assert cli("shipment", "reopen", "SHP-1", "--reason", "a declaration was missed").code == 0
        assert cli("shipment", "close", "SHP-1").code == 0

    def test_reopening_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrived_and_closed(cli)
        cli("shipment", "reopen", "SHP-1", "--reason", "a declaration was missed")
        rows = _json(cli("audit", "list", "--entity", "shipment"))["rows"]
        assert any(row["action"] == "reopen" for row in rows)


class TestRefusals:
    def test_an_open_shipment_does_not_reopen(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "reopen", "SHP-1", "--reason", "not closed yet").code != 0

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _arrived_and_closed(cli)
        assert cli("shipment", "reopen", "SHP-1", "--reason", "  ").code != 0

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "reopen", "SHP-404", "--reason", "typo").code != 0


class TestCloseout:
    def test_a_cleared_consignment_is_ready(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        payload = _json(cli("shipment", "closeout"))
        assert payload["ready"] == 1
        assert payload["ready_rows"][0]["shipment"] == "SHP-1"

    def test_an_open_declaration_keeps_it_waiting(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("shipment", "arrive", "SHP-1").code == 0
        payload = _json(cli("shipment", "closeout"))
        assert payload["waiting"] == 1
        assert payload["waiting_rows"][0]["open_declarations"] == 1
        assert payload["waiting_rows"][0]["reasons"]

    def test_a_shipment_that_has_not_arrived_is_not_in_the_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("shipment", "closeout"))
        assert payload["shipments"] == 0

    def test_a_closed_shipment_leaves_the_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrived_and_closed(cli)
        payload = _json(cli("shipment", "closeout"))
        assert payload["shipments"] == 0
