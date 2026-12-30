"""Dormant traders: the accounts that stopped lodging, and what they still hold."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _bond(cli: Callable[..., CliResult], *, reference: str = "BND-1") -> None:
    valid_until = (datetime.now(tz=UTC) + timedelta(days=300)).isoformat()
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--kind",
        "surety",
        "--limit",
        "5000",
        "--valid-until",
        valid_until,
    )
    assert added.code == 0, added.text


class TestDormancy:
    def test_a_trader_who_never_lodged_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "dormant-traders"))
        row = payload["rows"][0]
        assert row["trader"] == "ACME"
        assert row["never_lodged"] is True
        assert row["last_lodged"] is None
        assert row["days_quiet"] is None

    def test_a_fresh_lodgement_keeps_the_account_live(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "dormant-traders", "--days", "30"))
        assert payload["traders"] == 0

    def test_a_wide_window_still_hides_a_live_account(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _json(cli("report", "dormant-traders", "--days", "365"))["traders"] == 0

    def test_what_the_account_still_holds_is_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli)
        row = _json(cli("report", "dormant-traders"))["rows"][0]
        assert row["bond_headroom"] == "$5,000.00"
        assert row["licences"] == 1
        assert row["holds_something"] is True

    def test_a_quiet_account_holding_nothing_is_flagged_as_such(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        payload = _json(cli("report", "dormant-traders"))
        rows = {row["trader"]: row for row in payload["rows"]}
        assert rows["BETA"]["holds_something"] is False
        assert payload["holding"] == 1

    def test_the_accounts_holding_something_come_first(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli("trader", "add", "--code", "BETA", "--name", "Beta Imports")
        assert added.code == 0, added.text
        payload = _json(cli("report", "dormant-traders"))
        assert payload["rows"][0]["trader"] == "ACME"

    def test_a_zero_day_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "dormant-traders", "--days", "0").code == 2
