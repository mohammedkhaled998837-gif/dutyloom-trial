"""Charges the client is arguing about."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _open(cli: Callable[..., CliResult], reason: str = "duty assessed at the wrong rate") -> CliResult:
    return cli("dispute", "open", "--declaration", "DECL-1", "--reason", reason)


class TestOpeningADispute:
    def test_a_dispute_opens_and_is_listed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        opened = _open(cli)
        assert opened.code == 0, opened.text
        assert opened.first()["state"] == "open"
        assert opened.first()["opened_by"] == "tester"
        assert _json(cli("dispute", "list"))["open"] == 1

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        assert _open(cli, reason="   ").code == 2

    def test_one_charge_cannot_be_disputed_twice_at_once(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _open(cli).code == 0
        assert _open(cli).code == 2

    def test_a_declaration_with_no_assessment_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("declaration", "create", "--number", "DECL-D", "--shipment", "SHP-1", "--currency", "EUR")
        assert _open(cli).code == 2


class TestSettling:
    def test_a_dispute_can_be_resolved(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        dispute_id = str(_open(cli).first()["id"])
        settled = cli(
            "dispute",
            "settle",
            "--dispute",
            dispute_id,
            "--resolution",
            "rate corrected and the difference refunded",
        )
        assert settled.code == 0, settled.text
        assert settled.first()["state"] == "resolved"
        assert _json(cli("dispute", "list"))["open"] == 0

    def test_a_dispute_can_be_withdrawn(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        dispute_id = str(_open(cli).first()["id"])
        settled = cli(
            "dispute",
            "settle",
            "--dispute",
            dispute_id,
            "--resolution",
            "client withdrew after seeing the valuation",
            "--withdrawn",
        )
        assert settled.code == 0, settled.text
        assert settled.first()["state"] == "withdrawn"

    def test_settling_needs_words(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        dispute_id = str(_open(cli).first()["id"])
        assert cli("dispute", "settle", "--dispute", dispute_id, "--resolution", " ").code == 2

    def test_a_closed_dispute_cannot_be_closed_again(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = str(_open(cli).first()["id"])
        assert cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "fixed").code == 0
        assert cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "again").code == 2


class TestWhatADisputeStops:
    def test_a_disputed_balance_cannot_be_written_off(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _open(cli).code == 0
        result = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
        )
        assert result.code == 2

    def test_settling_the_dispute_lets_the_write_off_through(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = str(_open(cli).first()["id"])
        cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "client was right")
        result = cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
        )
        assert result.code == 0, result.text

    def test_an_open_dispute_is_on_the_action_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _open(cli).code == 0
        kinds = [row["kind"] for row in _json(cli("report", "actions"))["rows"]]
        assert "dispute_open" in kinds

    def test_the_identities_still_hold_with_a_dispute_open(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _open(cli).code == 0
        assert _json(cli("data", "invariants"))["holds"] is True


class TestSettlingWithMoney:
    def _dispute(self, cli: Callable[..., CliResult]) -> str:
        opened = _open(cli)
        assert opened.code == 0, opened.text
        return str(opened.first()["id"])

    def test_settling_in_the_clients_favour_opens_the_refund(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        # Money has to be on the account for a refund to give any back: pay the charge,
        # then amend it down so there is an overpayment to claim.
        assert (
            cli(
                "payment",
                "record",
                "--trader",
                "ACME",
                "--amount",
                lodged["total"],
                "--method",
                "transfer",
                "--received-at",
                "2026-12-10T10:00:00+00:00",
            ).code
            == 0
        )
        assert cli("declaration", "amend", "--declaration", "DECL-1", "--reason", "value corrected").code == 0
        assert cli("declaration", "set-costs", "--declaration", "DECL-1", "--freight", "10").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-1").code == 0
        assert cli("declaration", "assess", "--declaration", "DECL-1").code == 0
        dispute_id = self._dispute(cli)
        settled = cli(
            "dispute",
            "settle",
            "--dispute",
            dispute_id,
            "--resolution",
            "rate corrected",
            "--refund",
            "5.00",
        )
        assert settled.code == 0, settled.text
        assert settled.payload is not None
        assert settled.payload["refund"] is not None

    def test_a_withdrawn_dispute_cannot_carry_a_refund(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        dispute_id = self._dispute(cli)
        result = cli(
            "dispute",
            "settle",
            "--dispute",
            dispute_id,
            "--resolution",
            "client withdrew",
            "--withdrawn",
            "--refund",
            "10.00",
        )
        assert result.code == 2
