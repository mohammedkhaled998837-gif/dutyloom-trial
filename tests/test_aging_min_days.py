"""``report aging --min-days``: the list a chase call works from.

The filter narrows the whole report, because the question it answers is what is left on the old
debt rather than what is left on all of it. The tests pin that the rows go, that the totals follow
them, and that a negative floor behaves like no floor at all.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestMinDays:
    def test_no_filter_lists_the_balance(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payload = _json(cli("report", "aging"))
        assert payload["rows"]

    def test_a_high_floor_hides_a_young_balance(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "aging", "--min-days", "365"))
        assert payload["rows"] == []

    def test_the_totals_follow_the_filter(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        whole = _json(cli("report", "aging"))
        filtered = _json(cli("report", "aging", "--min-days", "365"))
        assert filtered["total_outstanding"] == "$0.00"
        assert whole["total_outstanding"] != "$0.00"
        assert sum(bucket["count"] for bucket in filtered["buckets"]) == 0

    def test_a_negative_floor_is_treated_as_none(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "aging", "--min-days", "-5"))
        assert payload["rows"]

    def test_the_filter_still_narrows_to_a_trader(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "aging", "--trader", "ACME", "--min-days", "0"))
        assert payload["rows"]
        assert payload["rows"][0]["trader"] == "ACME"
