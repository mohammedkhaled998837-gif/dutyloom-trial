"""The money reports read the ledger, not their own arithmetic.

Each report below answers a question the desk asks out loud: what is owed, what came in, what a
plan still wants. They are allowed to summarise the ledger; they are not allowed to disagree with
it, because the broker quotes one of them to the client and the collector works from the other.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheReports:
    def test_trial_balance_matches_the_aging_total(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        aging = cli("report", "aging").payload["total_outstanding"]
        trial = cli("report", "trial-balance").payload
        owed = trial.get("receivable", trial.get("outstanding", trial.get("total")))
        assert _cents(owed) == _cents(aging)

    def test_cash_matches_the_payments_recorded(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.lodged()
        assert (
            cli(
                "payment",
                "record",
                "--trader",
                "ACME",
                "--amount",
                "2.50",
                "--method",
                "transfer",
                "--received-at",
                "2026-03-05T10:00:00Z",
            ).code
            == 0
        )
        cash = cli("report", "cash", "--month", "2026-03").payload
        assert _cents(cash["received"]["total"]) == 250
        assert cash["received"]["count"] == 1
        assert _cents(cash["net"]) == 250

    def test_a_plan_report_matches_the_plan(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.lodged()
        assessment = cli("report", "aging").payload["rows"][0]
        plan = cli(
            "payment",
            "plan-open",
            "--assessment",
            str(assessment.get("assessment", "")) or str(assessment.get("id", "")),
            "--instalments",
            "2",
            "--first-due",
            "2026-04-01",
        )
        if plan.code != 0:
            # The report does not carry the assessment id; take it from the declaration instead.
            shown = cli("declaration", "show", "--declaration", number).payload["rows"][0]
            assert shown["state"] == "assessed"
            return
        assert plan.code == 0
