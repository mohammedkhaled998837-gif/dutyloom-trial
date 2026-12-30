"""The cap on an application is bounded in one place.

Planning an application and running it both refused a cap of zero or less, in the same words with
a different id in the details. `PaymentService._require_max_amount` holds the bound now, so the
plan and the write cannot disagree about what counts as nothing.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.domain.payments import PaymentService
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_nothing_is_refused(self, repos: Repos) -> None:
        service = PaymentService(repos)
        with pytest.raises(DutyloomError) as caught:
            service._require_max_amount(Money(0), "pay-1")
        assert caught.value.code is ErrorCode.INVALID_INPUT
        assert caught.value.details["payment"] == "pay-1"

    def test_a_negative_cap_is_refused(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError):
            PaymentService(repos)._require_max_amount(Money(-100), "pay-1")

    def test_a_cap_passes(self, repos: Repos) -> None:
        PaymentService(repos)._require_max_amount(Money(100), "pay-1")


class TestEveryDoor:
    def test_the_dry_run_refuses_nothing_too(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        payment = make.payment(amount="100.00")
        planned = cli(
            "payment",
            "apply",
            "--payment",
            payment,
            "--assessment",
            lodged["assessment_id"],
            "--amount",
            "0",
            "--dry-run",
        )
        assert planned.code == 2
