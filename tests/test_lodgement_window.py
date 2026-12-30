"""The window a declaration may be lodged within, counted from arrival.

The window is a rule of the regime, not of this tool, so it is imported: a
jurisdiction that allows none leaves it at zero.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], number: str = "DECL-9") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


class TestWindow:
    def test_no_window_lets_the_lodgement_through(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert cli("declaration", "lodge", "--declaration", "DECL-9").code == 0

    def test_a_closed_window_refuses_the_lodgement(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert cli("config", "set-lodgement-window", "--days", "30").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-9").code != 0

    def test_a_wide_window_lets_it_through(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert cli("config", "set-lodgement-window", "--days", "400").code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-9").code == 0

    def test_the_setting_shows_in_the_settings_view(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-lodgement-window", "--days", "21").code == 0
        assert _json(cli("config", "show"))["lodgement_window_days"] == 21

    def test_zero_means_no_window(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("config", "set-lodgement-window", "--days", "0").code == 0
        _draft(cli)
        assert cli("declaration", "lodge", "--declaration", "DECL-9").code == 0

    def test_readiness_reports_the_window(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        assert cli("config", "set-lodgement-window", "--days", "30").code == 0
        payload = cli("declaration", "readiness", "--declaration", "DECL-9")
        assert payload.code == 1
        assert payload.payload is not None
        checks = {row["check"]: row for row in payload.payload["checks"]}  # type: ignore[index,union-attr]
        assert checks["window"]["ok"] is False

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "set-lodgement-window", "--days", "-1").code != 0
