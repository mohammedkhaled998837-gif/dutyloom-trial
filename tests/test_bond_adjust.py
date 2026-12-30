"""A bond's limit and expiry can be renegotiated, and never below what is used."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _bond(cli: Callable[..., CliResult]) -> str:
    added = cli(
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        "BOND-ADJ",
        "--kind",
        "surety",
        "--limit",
        "1000",
        "--valid-until",
        "2027-01-01T00:00:00+00:00",
    )
    assert added.code == 0, added.text
    return "BOND-ADJ"


class TestAdjustingABond:
    def test_a_limit_can_be_raised(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        reference = _bond(cli)
        adjusted = cli(
            "bond",
            "adjust",
            "--bond",
            reference,
            "--limit",
            "2500",
            "--reason",
            "underwriter increased the surety",
        )
        assert adjusted.code == 0, adjusted.text
        assert adjusted.first()["limit"] == "$2,500.00"

    def test_an_expiry_can_be_moved(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        reference = _bond(cli)
        adjusted = cli(
            "bond",
            "adjust",
            "--bond",
            reference,
            "--valid-until",
            "2028-01-01T00:00:00+00:00",
            "--reason",
            "renewed for another year",
        )
        assert adjusted.code == 0, adjusted.text
        assert str(adjusted.first()["valid_until"]).startswith("2028-01-01")

    def test_a_reason_is_required(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        reference = _bond(cli)
        assert cli("bond", "adjust", "--bond", reference, "--limit", "2000", "--reason", " ").code == 2

    def test_nothing_to_change_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        reference = _bond(cli)
        assert cli("bond", "adjust", "--bond", reference, "--reason", "why not").code == 2

    def test_an_unknown_reference_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("bond", "adjust", "--bond", "NOPE", "--limit", "10", "--reason", "x").code == 2
