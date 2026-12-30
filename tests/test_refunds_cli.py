"""The refund claim commands, from the command line.

The lifecycle itself is covered against the service, where an overpayment can be
created on the same connection the fixture holds. What is tested here is the part
only the CLI owns: the argument rules, the exit statuses, and what a list with
nothing in it looks like.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _assessment(cli: Callable[..., CliResult]) -> str:
    row = cli("declaration", "show", "--declaration", "DECL-1").first()
    return str(row["assessments"][0]["id"])


class TestRefundCommands:
    def test_a_claim_beyond_the_overpayment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        result = cli(
            "payment",
            "refund-open",
            "--assessment",
            _assessment(cli),
            "--amount",
            "10.00",
            "--reason",
            "nothing overpaid",
        )
        assert result.code == 2

    def test_an_empty_list_answers_with_zero(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        listed = cli("payment", "refund-list")
        assert listed.code == 0, listed.text
        assert listed.payload is not None
        assert listed.payload["claims"] == 0

    def test_a_decision_on_an_unknown_claim_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("payment", "refund-decide", "--claim", "rfd_nope", "--approve")
        assert result.code == 2

    def test_paying_an_unknown_claim_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("payment", "refund-pay", "--claim", "rfd_nope", "--reference", "X").code == 2
