"""An instalment payment is bounded once, on the instalment itself.

The service asked before it allocated the money and the store asked before it moved the row,
with two copies of the same refusal. Both now ask ``Instalment.require_take``, so a caller
cannot tell which door turned it away.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

import pytest

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.plans import Instalment
from tests.conftest import CliResult
from tests.factories import Factories


def _instalment(*, amount: str = "100.00", paid: str = "40.00") -> Instalment:
    return Instalment(
        id="inst-1",
        plan_id="plan-1",
        sequence=1,
        due_on=date(2026, 3, 2),
        amount=Money.parse(amount),
        paid=Money.parse(paid),
    )


class TestTheRule:
    def test_the_instalment_holds_it(self) -> None:
        instalment = _instalment()
        instalment.require_take(Money.parse("60.00"))
        with pytest.raises(DutyloomError) as caught:
            instalment.require_take(Money.parse("60.01"))
        assert caught.value.code is ErrorCode.INVALID_MONEY

    def test_the_refusal_names_what_is_still_owed(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            _instalment().require_take(Money.parse("60.01"))
        assert caught.value.details["outstanding"] == "60.00"
        assert caught.value.details["instalment"] == 1

    def test_nothing_is_taken_for_free(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            _instalment().require_take(Money(0))
        assert caught.value.code is ErrorCode.INVALID_MONEY

    def test_the_store_path_refuses_the_overpayment(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        plan = cli(
            "payment",
            "plan-open",
            "--assessment",
            lodged["assessment_id"],
            "--instalments",
            "2",
            "--first-due",
            (datetime.now(tz=timezone.utc).date() + timedelta(days=3)).isoformat(),
            "--interval-days",
            "30",
        ).payload
        plan_id = str(plan["plan"])
        payment = make.payment(amount="10.00")
        over = cli(
            "payment",
            "plan-pay",
            "--plan",
            plan_id,
            "--sequence",
            "1",
            "--payment",
            payment,
            "--amount",
            "9999.00",
        )
        assert over.code != 0
