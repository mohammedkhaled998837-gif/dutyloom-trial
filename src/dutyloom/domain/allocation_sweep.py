"""Putting the money the broker holds onto the charges it answers.

Money arrives and is recorded, and the allocation happens later - or does not happen, because
the charge it was meant for was voided, amended, or not yet written. That money sits on the
payment, the ageing report chases charges it already answers, and the trader's statement shows
a credit that is really a settlement waiting to be made.

The sweep reads the payments still holding money, oldest first, and applies each to the charges
its own trader owes, oldest first - the same order and the same rule a single allocation uses,
so a swept ledger and a hand-allocated one cannot differ. It never invents money: a payment
settles what is owed, and whatever is left stays on the payment as credit.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.payments import AllocationOutcome, PaymentService
from dutyloom.errors import DutyloomError
from dutyloom.money import Money
from dutyloom.spec.billing import Payment
from dutyloom.spec.common import text_of


@dataclass(frozen=True)
class SweptPayment:
    """One payment the sweep touched, and what it settled."""

    payment: str
    trader: str
    amount: Money
    applied: Money
    left: Money
    declarations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "payment": self.payment,
            "trader": self.trader,
            "amount": self.amount.format(symbol="$"),
            "applied": self.applied.format(symbol="$"),
            "left": self.left.format(symbol="$"),
            "declarations": list(self.declarations),
        }


@dataclass
class SweepResult:
    """What the sweep did, or would do on a dry run."""

    dry_run: bool
    swept: list[SweptPayment] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    @property
    def applied(self) -> Money:
        return Money(sum(row.applied.cents for row in self.swept))

    def to_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "payments": len(self.swept),
            "applied": self.applied.format(symbol="$"),
            "skipped": len(self.skipped),
            "rows": [row.to_dict() for row in self.swept],
            "skipped_rows": [{"payment": payment, "reason": reason} for payment, reason in self.skipped],
        }


def sweep(repos: Repos, *, trader_id: str | None = None, dry_run: bool = False) -> SweepResult:
    """Apply every payment still holding money to its own trader's oldest charges.

    The queue is read as one uncapped query with the trader filter inside it: a sweep that
    paged first and filtered afterwards skipped payments it had already decided to apply, and
    reported less money applied than the book was holding (docs/lessons.md).
    """
    service = PaymentService(repos)
    result = SweepResult(dry_run=dry_run)
    for raw in repos.billing.unapplied_all(trader_id=trader_id):
        payment_id = text_of(raw, "payment_id")
        payment = repos.billing.get_payment(payment_id)
        trader = repos.traders.get(payment.trader_id)
        if dry_run:
            # The plan is the same walk the real run makes, not a second guess at it: a dry run
            # that lists a declaration the money would never reach is worse than no dry run.
            try:
                plan = service.preview_credit(payment.id)
            except DutyloomError as exc:
                result.skipped.append((payment.id, exc.code.value))
                continue
            _record(result, payment, trader.code, plan.allocations, plan.unallocated)
            continue
        try:
            outcome = service.allocate_credit(payment.id)
        except DutyloomError as exc:
            result.skipped.append((payment.id, exc.code.value))
            continue
        _record(result, payment, trader.code, outcome.allocations, outcome.unallocated)
    return result


def _record(
    result: SweepResult,
    payment: Payment,
    trader: str,
    allocations: Sequence[AllocationOutcome],
    left: Money,
) -> None:
    """Write one payment into the sweep, or say why it was skipped.

    The dry run and the real run each built the same row and the same skip reason from a plan
    they had just walked. The row belongs in one place, so a sweep that lists a payment the run
    would not touch cannot happen.
    """
    applied = Money(sum(allocation.amount.cents for allocation in allocations))
    if applied.cents == 0:
        result.skipped.append((payment.id, "no charge to claim it"))
        return
    result.swept.append(
        SweptPayment(
            payment=payment.id,
            trader=trader,
            amount=payment.amount,
            applied=applied,
            left=left,
            declarations=tuple(allocation.declaration_number for allocation in allocations),
        )
    )
