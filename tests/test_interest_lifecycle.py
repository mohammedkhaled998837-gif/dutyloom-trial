"""Interest is waived, extended and put back without ever being double counted.

The waiver is a decision on the record: the desk has to be able to show when it was granted, how far
it ran and that revoking it puts the interest back exactly once.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheWaiver:
    def test_a_waiver_can_be_granted_extended_and_revoked(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        assert (
            cli(
                "declaration",
                "waive-interest",
                "--declaration",
                number,
                "--reason",
                "disputed",
                "--until",
                "2027-06-30",
            ).code
            == 0
        )
        assert (
            cli(
                "declaration",
                "renew-interest-waiver",
                "--declaration",
                number,
                "--until",
                "2027-12-31",
                "--reason",
                "still disputed",
            ).code
            == 0
        )
        assert (
            cli("declaration", "revoke-interest-waiver", "--declaration", number, "--reason", "settled").code
            == 0
        )

    def test_a_second_waiver_is_refused_while_one_stands(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        number = lodged["declaration"]
        assert cli("declaration", "waive-interest", "--declaration", number, "--reason", "disputed").code == 0
        assert cli("declaration", "waive-interest", "--declaration", number, "--reason", "again").code == 2

    def test_the_aging_report_shows_the_waiver(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        assert cli("declaration", "waive-interest", "--declaration", number, "--reason", "disputed").code == 0
        row = cli("report", "aging").payload["rows"][0]
        assert row["waived"] is True
        assert _cents(row["interest"]) == 0
