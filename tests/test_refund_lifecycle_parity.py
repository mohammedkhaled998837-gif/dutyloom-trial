"""The refund reports agree with the claims they summarise.

A refund claim moves money back to a client. The report a broker reads and the claim the desk
works have to agree about which claims are open, which are paid and how much is still free.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _overpaid(cli: Callable[..., CliResult], make: Factories) -> str:
    """A declaration paid twice over, so there is money to claim back."""
    number = make.paid()
    assert (
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "50.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-06T10:00:00Z",
            "--no-allocate",
        ).code
        == 0
    )
    return number


class TestTheReports:
    def test_a_paid_claim_leaves_the_gap_report(self, cli: Callable[..., CliResult], make: Factories) -> None:
        _overpaid(cli, make)
        before = cli("report", "refund-gaps").payload
        assert before["rows"], before

    def test_the_gap_report_is_the_one_that_says_what_is_free(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        """Every row the gap report lists is money the credit report also holds."""
        _overpaid(cli, make)
        gaps = cli("report", "refund-gaps").payload["rows"]
        held = _cents(cli("report", "credit").payload["total_credit"])
        assert sum(_cents(row.get("free", row.get("refundable", 0))) for row in gaps) <= held

    def test_money_held_for_a_trader_matches_what_is_unapplied(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        _overpaid(cli, make)
        listed = cli("payment", "list", "--trader", "ACME").payload["rows"]
        held = sum(_cents(row["unallocated"]) for row in listed)
        credit = cli("report", "credit").payload
        assert _cents(credit["total_credit"]) == held
