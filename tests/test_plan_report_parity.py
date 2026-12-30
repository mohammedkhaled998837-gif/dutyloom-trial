"""The plan report and the plan itself say the same thing about what is left.

`report plans` is the list the collector works from and `payment plan-show` is the one the desk
opens when a trader rings. They read the same plan, so they have to agree about its balance.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestThePlans:
    def test_the_report_names_the_plan_and_its_balance(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        plan = make.plan(lodged["assessment_id"])
        shown = cli("payment", "plan-show", "--plan", plan).payload
        report = cli("report", "plans").payload
        assert report["rows"], report
        row = report["rows"][0]
        assert _cents(row["outstanding"]) == _cents(shown["outstanding"])
        assert _cents(row["total"]) == _cents(shown["total"])

    def test_paying_an_instalment_moves_both(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        plan = make.plan(lodged["assessment_id"], parts=2)
        before = _cents(cli("report", "plans").payload["rows"][0]["outstanding"])
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "1.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
            "--no-allocate",
        )
        assert paid.code == 0
        payment = str(paid.payload["payment"]["id"])
        assert (
            cli(
                "payment",
                "plan-pay",
                "--plan",
                plan,
                "--instalment",
                "1",
                "--payment",
                payment,
                "--amount",
                "1.00",
            ).code
            == 0
        )
        after = _cents(cli("report", "plans").payload["rows"][0]["outstanding"])
        assert after == before - 100
