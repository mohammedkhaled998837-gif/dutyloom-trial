"""Both expiry reports take the same look-ahead window, refused in one place."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


class TestTheWindow:
    def test_the_licence_report_refuses_a_negative_window(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "licences", "--expiring-days", "-1").code == 2

    def test_the_bond_report_refuses_a_negative_window(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "bonds", "--expiring-days", "-1").code == 2

    def test_the_licence_report_accepts_zero(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "licences", "--expiring-days", "0").code == 0

    def test_the_bond_report_accepts_zero(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "bonds", "--expiring-days", "0").code == 0

    def test_a_normal_window_works_for_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "licences", "--expiring-days", "30").code == 0
        assert cli("report", "bonds", "--expiring-days", "30").code == 0
