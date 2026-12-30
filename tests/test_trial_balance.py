"""One page of movements, and a closing position that has to agree with the rules."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _movement(payload: dict[str, object], kind: str) -> dict[str, Any]:
    rows = payload["movements"]
    found = [row for row in rows if row["kind"] == kind]
    assert found, f"no movement called {kind}"
    return found[0]


class TestTrialBalance:
    def test_an_empty_ledger_closes_at_zero(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "trial-balance"))
        assert payload["closing"] == "$0.00"
        assert payload["outstanding"] == "$0.00"
        assert _movement(payload, "charges")["count"] == 0

    def test_a_charge_shows_and_closes_at_what_is_owed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "trial-balance"))
        assert _movement(payload, "charges")["total"] == lodged["total"]
        assert payload["outstanding"] == lodged["total"]
        assert payload["closing"] == lodged["total"]

    def test_a_receipt_and_its_allocation_close_the_gap(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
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
        )
        payload = _json(cli("report", "trial-balance"))
        assert _movement(payload, "receipts")["total"] == lodged["total"]
        assert payload["closing"] == "$0.00"

    def test_a_write_off_moves_the_closing_position(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "write-off",
            "--declaration",
            "DECL-1",
            "--amount",
            "100.00",
            "--reason",
            "customer gone",
        )
        payload = _json(cli("report", "trial-balance"))
        assert _movement(payload, "write_offs")["total"] == "$100.00"
        assert payload["written_off"] == "$100.00"
        assert payload["closing"] != lodged["total"]

    def test_the_closing_position_agrees_with_aging_and_credit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-12-10T10:00:00+00:00",
            "--no-allocate",
        )
        payload = _json(cli("report", "trial-balance"))
        aging = _json(cli("report", "aging"))
        credit = _json(cli("report", "credit"))
        assert payload["outstanding"] == aging["total_outstanding"]
        assert payload["credit"] == credit["total_credit"]

    def test_a_window_bounds_movements_and_the_closing_position(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(
            cli(
                "report",
                "trial-balance",
                "--since",
                "2020-01-01T00:00:00+00:00",
                "--until",
                "2020-12-31T00:00:00+00:00",
            )
        )
        assert _movement(payload, "charges")["count"] == 0
        # The 2020 book cannot contain a charge lodged years later.
        assert payload["outstanding"] == payload["closing"] == "$0.00"
        assert _json(cli("report", "trial-balance"))["outstanding"] == lodged["total"]

    def test_an_instant_that_does_not_parse_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("report", "trial-balance", "--since", "not-a-date").code == 2
