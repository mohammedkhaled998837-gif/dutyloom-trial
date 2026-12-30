"""`make.plan` and `make.refund_claim` set up the two money states a charge can be in.

Both need the assessment id, which the caller already holds from the `lodged` fixture, and both used
to be opened by hand in every test that needed them.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheFactories:
    def test_the_plan_factory_opens_one(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        plan = make.plan(lodged["assessment_id"])
        shown = cli("payment", "plan-show", "--plan", plan).payload
        assert shown["instalments"] == 3
        assert shown["cancelled_at"] is None

    def test_the_claim_factory_opens_one(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-05T10:00:00Z",
            "--no-allocate",
        )
        claim = make.refund_claim(lodged["assessment_id"])
        assert cli("payment", "refund-show", "--claim", claim).code == 0
