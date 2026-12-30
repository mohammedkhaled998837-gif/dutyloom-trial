"""Charges the client is arguing about, and how long the argument has run."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _open(cli: Callable[..., CliResult], reason: str = "duty assessed at the wrong rate") -> None:
    assert cli("dispute", "open", "--declaration", "DECL-1", "--reason", reason).code == 0


class TestDisputesReport:
    def test_nothing_disputed_reads_empty(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "disputes"))
        assert payload["rows"] == []
        assert payload["open"] == 0
        assert payload["at_stake"] == "$0.00"
        assert payload["oldest_days"] == 0

    def test_an_open_dispute_shows_the_money_at_stake(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open(cli)
        payload = _json(cli("report", "disputes"))
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["trader"] == "ACME"
        assert row["amount"] == lodged["total"]
        assert row["reason"] == "duty assessed at the wrong rate"
        assert payload["at_stake"] == lodged["total"]

    def test_a_settled_dispute_leaves_the_report(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open(cli)
        dispute_id = str(_json(cli("dispute", "list"))["rows"][0]["id"])
        assert cli("dispute", "settle", "--dispute", dispute_id, "--resolution", "fixed").code == 0
        assert _json(cli("report", "disputes"))["open"] == 0

    def test_the_oldest_argument_comes_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _open(cli)
        payload = _json(cli("report", "disputes"))
        assert payload["oldest_days"] >= 0
        assert payload["rows"][0]["age_days"] == payload["oldest_days"]
