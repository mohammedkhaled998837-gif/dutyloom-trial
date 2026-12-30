"""The room left under each trader's ceiling.

A ceiling is only useful if somebody reads it before the lodgement is refused.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _limit(cli: Callable[..., CliResult], amount: str, code: str = "ACME") -> None:
    assert cli("trader", "credit-limit", code, "--limit", amount).code == 0


class TestReport:
    def test_a_trader_without_a_ceiling_is_listed_apart(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "credit-ceiling"))
        assert payload["traders"] == 0
        assert payload["unlimited"] == 1
        assert payload["without_ceiling"] == ["ACME"]

    def test_a_ceiling_with_nothing_owed_reads_empty(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _limit(cli, "1000.00")
        row = _json(cli("report", "credit-ceiling"))["rows"][0]
        assert row["credit_limit"] == "$1,000.00"
        assert row["exposure"] == "$0.00"
        assert row["headroom"] == "$1,000.00"
        assert row["percent_used"] == "0.00"

    def test_the_duty_owed_counts_against_the_ceiling(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _limit(cli, "100000.00")
        row = _json(cli("report", "credit-ceiling"))["rows"][0]
        assert row["exposure"] == lodged["total"]
        assert row["over_limit"] is False

    def test_a_ceiling_that_covers_the_duty_is_not_flagged(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _limit(cli, "100000.00")
        payload = _json(cli("report", "credit-ceiling"))
        assert payload["over_limit"] == 0
        assert payload["nearly_full"] == 0

    def test_the_most_used_ceiling_comes_first(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _limit(cli, "1000.00")
        assert cli("trader", "add", "--code", "BETA", "--name", "Beta Ltd").code == 0
        _limit(cli, "100000.00", code="BETA")
        payload = _json(cli("report", "credit-ceiling"))
        rows = payload["rows"]
        assert rows[0]["trader"] == "ACME"
        assert rows[1]["trader"] == "BETA"
        assert payload["nearly_full"] == 1

    def test_a_cleared_ceiling_returns_to_the_unlimited_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _limit(cli, "1000.00")
        assert cli("trader", "credit-limit", "ACME", "--clear").code == 0
        payload = _json(cli("report", "credit-ceiling"))
        assert payload["traders"] == 0
        assert payload["without_ceiling"] == ["ACME"]
