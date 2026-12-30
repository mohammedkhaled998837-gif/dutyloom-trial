"""Cancelling a consignment that is not coming.

A cancelled order or a vessel that will not sail stops being something to wait
for. The shipment leaves the arrivals queue and the stuck-consignment report by
being recorded as cancelled rather than deleted: the file still has to show what
was expected and why it never came.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _shipment(
    cli: Callable[..., CliResult], *, reference: str = "SHP-9", arrival: str = "2026-05-01T00:00:00Z"
) -> CliResult:
    return cli(
        "shipment",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--mode",
        "sea",
        "--port",
        "EGALY",
        "--arrival",
        arrival,
    )


def _cancel(
    cli: Callable[..., CliResult], reference: str = "SHP-9", reason: str = "order cancelled"
) -> CliResult:
    return cli("shipment", "cancel", reference, "--reason", reason)


class TestCancel:
    def test_a_cancelled_shipment_says_so(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli).code == 0
        cancelled = _cancel(cli)
        assert cancelled.code == 0, cancelled.text
        assert cancelled.payload is not None
        assert cancelled.payload["status"] == "cancelled"

    def test_the_reason_is_kept(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _shipment(cli).code == 0
        assert _cancel(cli, reason="shipper returned the goods").code == 0
        shown = cli("shipment", "show", "SHP-9").payload
        assert shown is not None
        row = shown["rows"][0]
        assert row["cancel_reason"] == "shipper returned the goods"
        assert row["cancelled_at"] is not None

    def test_a_cancelled_shipment_leaves_the_expected_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli).code == 0
        assert _cancel(cli).code == 0
        payload = cli("shipment", "list", "--status", "expected").payload
        assert payload is not None
        references = [row["reference"] for row in payload["rows"]]
        assert "SHP-9" not in references

    def test_a_cancelled_shipment_leaves_the_stuck_report(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli, arrival="2026-03-01T00:00:00Z").code == 0
        before = cli("report", "shipments", "--stuck-days", "1").payload
        assert before is not None
        stuck_before = before["stuck"]
        assert _cancel(cli).code == 0
        after = cli("report", "shipments", "--stuck-days", "1").payload
        assert after is not None
        assert after["stuck"] == stuck_before - 1

    def test_the_cancellation_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli).code == 0
        assert _cancel(cli).code == 0
        payload = cli("audit", "list", "--entity", "shipment").payload
        assert payload is not None
        assert any(row["action"] == "cancel" for row in payload["rows"])


class TestRefusals:
    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert _shipment(cli).code == 0
        assert cli("shipment", "cancel", "SHP-9", "--reason", "   ").code != 0

    def test_an_arrived_shipment_cannot_be_cancelled(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli).code == 0
        assert cli("shipment", "arrive", "SHP-9").code == 0
        assert _cancel(cli).code != 0

    def test_a_second_cancellation_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli).code == 0
        assert _cancel(cli).code == 0
        assert _cancel(cli, reason="again").code != 0

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _cancel(cli, reference="NOPE").code != 0

    def test_an_open_declaration_stops_the_cancellation(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _shipment(cli).code == 0
        created = cli(
            "declaration",
            "create",
            "--number",
            "DECL-9",
            "--shipment",
            "SHP-9",
            "--currency",
            "EUR",
        )
        assert created.code == 0, created.text
        refused = _cancel(cli)
        assert refused.code != 0
        assert cli("shipment", "show", "SHP-9").payload["rows"][0]["status"] == "expected"
