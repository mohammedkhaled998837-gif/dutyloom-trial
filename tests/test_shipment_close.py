"""Closing a consignment once everything on it has cleared.

A shipment is a physical thing the broker stops carrying when the last declaration on it is
released or withdrawn, and it is refused while a single declaration is still open.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _arrive(cli: Callable[..., CliResult], reference: str = "SHP-1") -> None:
    assert cli("shipment", "arrive", reference).code == 0


class TestClose:
    def test_an_arrived_shipment_with_nothing_open_closes(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrive(cli)
        payload = _json(cli("shipment", "close", "SHP-1"))
        assert payload["status"] == "closed"

    def test_a_closed_shipment_is_no_longer_stuck(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrive(cli)
        cli("shipment", "close", "SHP-1")
        payload = _json(cli("report", "shipments"))
        row = next(row for row in payload["rows"] if row["reference"] == "SHP-1")
        assert row["status"] == "closed"
        assert row["stuck"] is False

    def test_closing_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _arrive(cli)
        cli("shipment", "close", "SHP-1")
        rows = _json(cli("audit", "list", "--entity", "shipment"))["rows"]
        assert any(row["action"] == "transition" for row in rows)


class TestClosable:
    def test_a_shipment_that_has_not_arrived_says_why(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("shipment", "closable", "SHP-1")
        assert result.payload is not None
        assert result.payload["closable"] is False
        assert result.code != 0
        assert result.payload["reasons"]

    def test_an_open_declaration_stops_the_close(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _arrive(cli)
        result = cli("shipment", "closable", "SHP-1")
        assert result.payload is not None
        assert result.payload["closable"] is False
        assert result.payload["open_declarations"] == 1

    def test_a_cleared_shipment_is_closable(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _arrive(cli)
        assert cli("declaration", "void", "--declaration", "DECL-1", "--reason", "withdrawn").code == 0
        result = cli("shipment", "closable", "SHP-1")
        assert result.payload is not None
        assert result.payload["closable"] is True
        assert result.code == 0


class TestRefusals:
    def test_an_open_declaration_refuses_the_close(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _arrive(cli)
        assert cli("shipment", "close", "SHP-1").code != 0

    def test_a_cancelled_shipment_cannot_be_closed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "cancel", "SHP-1", "--reason", "returned to shipper").code == 0
        assert cli("shipment", "close", "SHP-1").code != 0

    def test_closing_twice_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _arrive(cli)
        assert cli("shipment", "close", "SHP-1").code == 0
        assert cli("shipment", "close", "SHP-1").code != 0

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "close", "SHP-404").code != 0
