"""The refund queue with ages and declarations.

A queue without ages is a list of names: a claim submitted three weeks ago and one
opened this morning look the same.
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


def _claim(cli: Callable[..., CliResult], lodged: dict[str, str], amount: str = "20.00") -> str:
    cents = round(float(lodged["total"].lstrip("$")) * 100) + round(float(amount) * 100)
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        f"{cents / 100:.2f}",
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text
    opened = cli(
        "payment",
        "refund-open",
        "--assessment",
        lodged["assessment_id"],
        "--amount",
        amount,
        "--reason",
        "paid twice by mistake",
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["claim"])


class TestList:
    def test_a_claim_carries_its_declaration(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged)
        payload = _json(cli("payment", "refund-list"))
        assert payload["claims"] == 1
        row = payload["rows"][0]
        assert row["declaration"] == "DECL-1"
        assert row["days_open"] == 0

    def test_the_state_filter_narrows_it(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        claim = _claim(cli, lodged)
        assert cli("payment", "refund-submit", "--claim", claim).code == 0
        assert _json(cli("payment", "refund-list", "--state", "submitted"))["claims"] == 1
        assert _json(cli("payment", "refund-list", "--state", "open"))["claims"] == 0

    def test_the_trader_filter_narrows_it(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _claim(cli, lodged)
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        assert _json(cli("payment", "refund-list", "--trader", "BETA"))["claims"] == 0
        assert _json(cli("payment", "refund-list", "--trader", "ACME"))["claims"] == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "refund-list", "--trader", "NOPE").code != 0

    def test_the_limit_caps_the_list(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _claim(cli, lodged)
        assert _json(cli("payment", "refund-list", "--limit", "0"))["claims"] == 0

    def test_an_empty_ledger_reads_empty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("payment", "refund-list"))
        assert payload["rows"] == []
        assert payload["claims"] == 0
