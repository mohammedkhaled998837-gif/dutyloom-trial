"""Sweeping lapsed bonds, so a deferral is not refused at the worst moment."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _bond(cli: Callable[..., CliResult], reference: str, valid_until: str) -> None:
    assert (
        cli(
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
        ).code
        == 0
    )


class TestBondExpirySweep:
    def test_a_lapsed_bond_is_expired_by_the_sweep(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-OLD", "2026-01-01T00:00:00+00:00")
        swept = cli("bond", "expire")
        assert swept.code == 0, swept.text
        assert swept.payload is not None
        assert swept.payload["expired"] == 1
        assert swept.payload["rows"][0]["state"] == "expired"

    def test_a_bond_still_in_date_is_left_alone(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-LIVE", "2027-01-01T00:00:00+00:00")
        swept = cli("bond", "expire")
        assert swept.code == 0, swept.text
        assert swept.payload is not None
        assert swept.payload["expired"] == 0

    def test_the_sweep_is_idempotent(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _bond(cli, "BOND-OLD", "2026-01-01T00:00:00+00:00")
        assert cli("bond", "expire").payload["expired"] == 1
        assert cli("bond", "expire").payload["expired"] == 0

    def test_an_expired_bond_cannot_be_deferred_against(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _bond(cli, "BOND-OLD", "2026-01-01T00:00:00+00:00")
        assert cli("bond", "expire").code == 0
        deferred = cli(
            "bond",
            "defer",
            "--bond",
            "BOND-OLD",
            "--declaration",
            "DECL-1",
            "--amount",
            "10.00",
        )
        assert deferred.code == 2
