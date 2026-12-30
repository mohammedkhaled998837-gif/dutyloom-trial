"""Money handed back ends the credit; it does not double it.

A trader holding a hundred had it returned, and the statement read two hundred: the refund was
recorded with the sign of a receipt, so the balance moved away from zero instead of towards it.
Every report that adds the same money up then disagreed with the others.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _in_credit(cli: Callable[..., CliResult]) -> None:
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


def _return_it(cli: Callable[..., CliResult]) -> None:
    returned = cli(
        "payment",
        "credit-refund",
        "--trader",
        "BETA",
        "--amount",
        "100.00",
        "--reason",
        "overpayment returned",
        "--received-at",
        "2026-04-10T09:00:00Z",
    )
    assert returned.code == 0, returned.text


class TestReturningACredit:
    def test_the_statement_closes_at_zero(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _in_credit(cli)
        _return_it(cli)
        statement = cli("report", "statement", "--trader", "BETA", "--until", "2026-12-31T00:00:00Z").payload
        assert statement is not None
        assert statement["closing_balance"] == "$0.00", statement
        kinds = [row["kind"] for row in statement["rows"]]
        assert "credit_refund" in kinds, kinds

    def test_the_three_reports_agree(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _in_credit(cli)
        _return_it(cli)
        statement = cli("report", "statement", "--trader", "BETA", "--until", "2026-12-31T00:00:00Z").payload
        exposure = cli("report", "exposure").payload
        balance = cli("report", "trial-balance").payload
        assert statement is not None
        assert exposure is not None
        assert balance is not None
        beta = [row for row in exposure["rows"] if row["trader"] == "BETA"]
        # Nothing owed and nothing held: the account is settled, and the reports say so together.
        assert beta == [], beta
        assert statement["closing_balance"] == balance["closing"], (statement, balance)
        assert exposure["total_credit"] == balance["credit"], (exposure, balance)
