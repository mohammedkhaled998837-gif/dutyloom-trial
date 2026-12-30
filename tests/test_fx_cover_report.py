"""Exchange rates, how old the one in force is, and what depends on it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestFxCoverCommand:
    def test_the_seeded_rate_is_listed(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "fx"))
        row = payload["rows"][0]
        assert row["currency"] == "EUR"
        assert row["rate"] == "1.100000"
        assert row["age_days"] > 0
        assert payload["currencies"] == 1

    def test_a_declaration_counts_against_its_currency(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "fx"))
        assert payload["rows"][0]["declarations"] == 1

    def test_an_old_rate_is_stale(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "fx"))
        assert payload["rows"][0]["stale"] is True
        assert payload["stale"] == 1

    def test_a_fresh_rate_is_not_stale(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(cli("report", "fx", "--stale-days", "3650"))
        assert payload["rows"][0]["stale"] is False
        assert payload["stale"] == 0

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "fx", "--stale-days", "-1").code == 2

    def test_the_newest_rate_for_a_currency_wins(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "fx",
                "record",
                "--currency",
                "EUR",
                "--rate",
                "1.25",
                "--effective-from",
                "2030-01-01T00:00:00Z",
            ).code
            == 0
        )
        payload = _json(cli("report", "fx"))
        assert payload["currencies"] == 1
        assert payload["rows"][0]["rate"] == "1.250000"
