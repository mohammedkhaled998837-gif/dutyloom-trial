"""Money the broker is holding that no charge has claimed.

A payment recorded and not applied is the refund nobody made and the declaration nobody
matched, so it is worth a list of its own, oldest first.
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


def _pay(cli: Callable[..., CliResult], amount: str, trader: str = "ACME") -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        trader,
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
        "--no-allocate",
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


class TestUnapplied:
    def test_no_payments_means_nothing_held(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "unapplied"))
        assert payload["payments"] == 0
        assert payload["total"] == "$0.00"

    def test_a_payment_that_settles_nothing_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "250.00")
        payload = _json(cli("report", "unapplied"))
        assert payload["payments"] == 1
        assert payload["total"] == "$250.00"
        assert payload["rows"][0]["trader"] == "ACME"

    def test_applying_it_takes_it_off_the_list(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "250.00")
        assert cli("payment", "allocate", "--payment", payment_id).code == 0
        assert _json(cli("report", "unapplied"))["payments"] == 0

    def test_a_partly_applied_payment_shows_what_is_left(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "1200.00")
        assert cli("payment", "allocate", "--payment", payment_id).code == 0
        payload = _json(cli("report", "unapplied"))
        assert payload["payments"] == 1
        assert payload["total"] == "$310.17"

    def test_the_trader_total_is_kept(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _pay(cli, "100.00")
        _pay(cli, "150.00")
        payload = _json(cli("report", "unapplied"))
        assert payload["traders"][0]["trader"] == "ACME"
        assert payload["traders"][0]["unapplied"] == "$250.00"
        assert payload["traders"][0]["payments"] == 2

    def test_a_reversed_payment_holds_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "300.00")
        assert cli("payment", "reverse", "--payment", payment_id, "--reason", "wrong payer").code == 0
        assert _json(cli("report", "unapplied"))["payments"] == 0
