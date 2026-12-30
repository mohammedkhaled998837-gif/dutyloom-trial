"""One statement per trader, and the totals that must agree with them."""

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


def _pay(cli: Callable[..., CliResult], amount: str) -> None:
    paid = cli(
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
    assert paid.code == 0, paid.text


class TestStatementsCommand:
    def test_an_empty_book_has_no_statements(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "statements"))
        assert payload["traders"] == 0
        assert payload["rows"] == []
        assert payload["closing_total"] == "$0.00"

    def test_a_charge_produces_one_statement(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "statements"))
        assert payload["traders"] == 1
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["closing_balance"] == lodged["total"]
        assert row["lines"] == 1
        assert payload["closing_total"] == lodged["total"]

    def test_a_partial_receipt_is_a_second_movement(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "100.00")
        payload = _json(cli("report", "statements"))
        row = payload["rows"][0]
        assert row["lines"] == 2
        assert row["closing_balance"] != "$0.00"

    def test_a_settled_account_leaves_the_batch(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, lodged["total"].lstrip("$"))
        payload = _json(cli("report", "statements"))
        assert payload["traders"] == 0
        assert payload["closing_total"] == "$0.00"

    def test_the_interest_shows_on_the_statement_row(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("config", "set-late-interest", "--rate", "12%").code == 0
        payload = _json(cli("report", "statements"))
        assert "interest" in payload["rows"][0]
        assert payload["interest_total"] == "$0.00"

    def test_a_bad_window_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "statements", "--since", "not-an-instant").code == 2

    def test_a_window_still_reports_the_charge(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "statements", "--since", "2020-01-01T00:00:00+00:00"))
        assert payload["traders"] == 1
        assert payload["closing_total"] == lodged["total"]
