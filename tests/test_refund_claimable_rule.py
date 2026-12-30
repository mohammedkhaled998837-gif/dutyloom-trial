"""Which claims hold money is one rule, and what is left to claim follows from it.

Opening, amending and reopening a claim each answered "how much is already claimed" with a
different set of claim states. A withdrawn claim counted against the trader on the opening path,
so a claim taken back could stop the same money being claimed again.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.clock import UTC
from dutyloom.domain.refunds import claimable
from dutyloom.money import Money
from dutyloom.spec.enums import RefundState
from dutyloom.spec.refunds import RefundClaim


def _claim(state: RefundState) -> RefundClaim:
    return RefundClaim(
        id="rfc-1",
        assessment_id="asm-1",
        trader_id="trd-1",
        amount=Money(100),
        reason="overpaid",
        state=state,
        reference=None,
        opened_at=datetime(2026, 3, 2, tzinfo=UTC),
        decided_at=None,
        paid_at=None,
        decision_note=None,
    )


class TestTheRule:
    def test_a_withdrawn_claim_holds_nothing(self) -> None:
        assert not _claim(RefundState.WITHDRAWN).is_open

    def test_a_rejected_claim_holds_nothing(self) -> None:
        assert not _claim(RefundState.REJECTED).is_open

    def test_a_paid_claim_does_not_hold_it_twice(self) -> None:
        """The money has already left the credit balance, so it is not subtracted again."""
        assert not _claim(RefundState.PAID).is_open

    def test_an_open_claim_holds_the_money(self) -> None:
        assert _claim(RefundState.OPEN).is_open

    def test_what_is_left_never_goes_below_nothing(self) -> None:
        assert claimable(Money(100), Money(250)).cents == 0

    def test_what_is_left_is_the_difference(self) -> None:
        assert claimable(Money(500), Money(200)).cents == 300
