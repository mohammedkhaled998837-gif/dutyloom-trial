"""An account in credit has a negative net due, not a settled one.

The broker asking "who owes me" needs to tell a trader who owes nothing from a trader the desk
owes. Clamping net due at zero made the second look like the first, and the report that answers
the question then hid a hundred dollars the desk was holding for somebody.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _pay_in_credit(cli: Callable[..., CliResult]) -> None:
    assert cli("trader", "add", "--code", "BETA", "--name", "Beta Trading").code == 0
    paid = cli(
        "payment",
        "record",
        "--trader",
        "BETA",
        "--amount",
        "100",
        "--method",
        "transfer",
        "--received-at",
        "2026-03-05T10:00:00Z",
        "--reference",
        "BETA-1",
    )
    assert paid.code == 0, paid.text


class TestTheSignOfWhatIsDue:
    def test_a_trader_in_credit_reads_negative(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay_in_credit(cli)
        payload = cli("report", "exposure").payload
        assert payload is not None
        rows = {row["trader"]: row for row in payload["rows"]}
        assert rows["BETA"]["outstanding"] == "$0.00"
        assert rows["BETA"]["credit"] == "$100.00"
        assert rows["BETA"]["net_due"] == "-$100.00", rows["BETA"]

    def test_the_statement_agrees_with_the_report(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay_in_credit(cli)
        exposure = {row["trader"]: row for row in cli("report", "exposure").payload["rows"]}
        statement = cli("report", "statement", "--trader", "BETA", "--since", "2026-01-01T00:00:00Z").payload
        assert statement is not None
        assert statement["closing_balance"] == exposure["BETA"]["net_due"]
