"""Giving back money the broker was holding.

A credit refund is not a refund claim: a claim says a charge was wrong and gives money
back against it, while this hands back money that never settled anything. The rule is
the same either way - a broker cannot give back more than it is holding - and the record
carries who paid it out and why.
"""

from __future__ import annotations

from datetime import datetime

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, require_positive
from dutyloom.spec.credit_refunds import CreditRefund


class CreditRefundService:
    """Hands back unclaimed money, on the record."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def refund(
        self,
        trader_id: str,
        *,
        amount: Money,
        reason: str,
        paid_at: datetime,
        reference: str | None = None,
    ) -> CreditRefund:
        note = require_reason(
            reason, message="giving money back needs a reason on the record", **{"trader": trader_id}
        )
        self.repos.session.require_occurred(paid_at)
        require_positive(amount, what="credit refund")
        held = self.repos.billing.credit_balance(trader_id, reserve_claims=True)
        if amount.cents > held.cents:
            raise DutyloomError(
                ErrorCode.PAYMENT_EXCEEDS_BALANCE,
                "the refund is more than the money being held on this account",
                details={"held": held.format(), "requested": amount.format()},
            )
        return self.repos.credit_refunds.create(
            trader_id=trader_id,
            amount=amount,
            reason=note,
            reference=reference,
            paid_at=paid_at,
            actor=self.repos.actor,
            receipt_cents=self.repos.billing.return_parts(trader_id, amount),
        )


__all__ = ["CreditRefundService"]
