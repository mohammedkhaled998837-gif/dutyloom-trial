"""``report inspections``: how often files are stopped, and for how long."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _hold(cli: Callable[..., CliResult], number: str, reason: str = "documents queried") -> None:
    held = cli("declaration", "hold", "--declaration", number, "--reason", reason)
    assert held.code == 0, held.text


class TestInspections:
    def test_an_unheld_book_has_no_episodes(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "inspections"))
        assert payload["episodes"] == 0
        assert payload["declarations_held"] == 0

    def test_an_open_hold_is_one_episode(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _hold(cli, "DECL-1")
        payload = _json(cli("report", "inspections"))
        assert payload["episodes"] == 1
        assert payload["open_now"] == 1
        assert payload["rows"][0]["open"] is True

    def test_the_reason_given_is_carried(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _hold(cli, "DECL-1", "value queried")
        payload = _json(cli("report", "inspections"))
        assert payload["rows"][0]["reason"] == "value queried"
        assert payload["by_reason"][0]["reason"] == "value queried"

    def test_clearing_the_hold_closes_the_episode(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "DECL-1")
        cleared = cli("declaration", "clear", "--declaration", "DECL-1")
        assert cleared.code == 0, cleared.text
        payload = _json(cli("report", "inspections"))
        assert payload["open_now"] == 0
        assert payload["rows"][0]["released_at"] is not None

    def test_a_second_hold_is_a_second_episode(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "DECL-1", "first")
        assert cli("declaration", "clear", "--declaration", "DECL-1").code == 0
        _hold(cli, "DECL-1", "second")
        payload = _json(cli("report", "inspections"))
        assert payload["episodes"] == 2
        assert payload["declarations_held"] == 1

    def test_the_duration_is_reported_in_days(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "DECL-1")
        payload = _json(cli("report", "inspections"))
        assert payload["rows"][0]["days"] == 0
        assert payload["longest_days"] == 0

    def test_the_trader_filter_narrows_the_read(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _hold(cli, "DECL-1")
        assert _json(cli("report", "inspections", "--trader", "ACME"))["episodes"] == 1


class TestRefusals:
    def test_a_limit_below_one_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "inspections", "--limit", "0").code != 0

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "inspections", "--trader", "NOPE").code != 0

    def test_an_unparseable_instant_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "inspections", "--since", "yesterday").code != 0
