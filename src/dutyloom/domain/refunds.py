"""Opening and settling a refund claim.

The amount a broker may claim is not a number they choose: it is what the ledger
already holds beyond the assessment - money allocated to a declaration that no
longer owes it. That figure is computed here, and a claim larger than it is
refused, because a refund the ledger cannot justify is how a ledger starts lying.

The lifecycle is the one an authority recognises: open, submit, decide, pay. Each
step is refused from the wrong state rather than silently accepted, so a claim
cannot be paid before it was approved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money, require_positive
from dutyloom.spec.enums import RefundState
from dutyloom.spec.refunds import RefundClaim

_NEXT: dict[RefundState, frozenset[RefundState]] = {
    RefundState.OPEN: frozenset({RefundState.SUBMITTED, RefundState.REJECTED, RefundState.WITHDRAWN}),
    RefundState.SUBMITTED: frozenset({RefundState.APPROVED, RefundState.REJECTED, RefundState.WITHDRAWN}),
    RefundState.APPROVED: frozenset({RefundState.PAID}),
    RefundState.REJECTED: frozenset(),
    RefundState.PAID: frozenset(),
    RefundState.WITHDRAWN: frozenset({RefundState.OPEN}),
}
WITHDRAWABLE = frozenset({RefundState.OPEN, RefundState.SUBMITTED})


@dataclass(frozen=True)
class RefundFile:
    """One refund claim with the money behind it.

    The overpayment is not a number anybody chose: it is what the ledger holds beyond the
    assessment, and ``claimed`` is how much of it other claims already asked for. Reading the
    two together is how somebody sees whether a claim is still covered.
    """

    claim: RefundClaim
    declaration: str
    trader: str
    overpaid: Money
    claimed: Money
    can_withdraw: bool

    @property
    def uncovered(self) -> Money:
        return Money(max(0, self.claim.amount.cents - self.overpaid.cents))

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.claim.to_dict(),
            "declaration": self.declaration,
            "trader": self.trader,
            "overpaid": self.overpaid.format(symbol="$"),
            "claimed": self.claimed.format(symbol="$"),
            "uncovered": self.uncovered.format(symbol="$"),
            "can_withdraw": self.can_withdraw,
        }


def overpaid(repos: Repos, assessment_id: str) -> Money:
    """What the trader has on account that no charge has claimed.

    Allocations are capped at the assessment total, so an overpayment never shows
    up as allocations above a charge. It shows up where it actually is: money
    received that nothing settled - the remainder left when an amendment shrank a
    charge the payment had already covered. Claims already made against that credit
    are subtracted by the caller, so the same money cannot be refunded twice.
    """
    assessment = repos.assessments.get(assessment_id)
    declaration = repos.declarations.get(assessment.declaration_id)
    allocated = repos.assessments.allocated_total(assessment.id)
    excess = max(0, allocated - assessment.total.cents)
    return Money(excess + repos.billing.credit_balance(declaration.trader_id).cents)


"""Which claims hold money against an overpayment.

A rejected claim was refused and a withdrawn one was taken back, so neither can be paid out and
neither should shrink what the trader may still claim. A paid claim has already left the credit
balance, so counting it again would subtract the same money twice. `RefundClaim.is_open` is the
rule; opening, amending and reopening a claim each used to answer it with a different set.
"""


def claimable(available: Money, held: Money) -> Money:
    """What is left of an overpayment after the claims that still hold money."""
    return Money(max(0, available.cents - held.cents))


class RefundService:
    """Opens claims and moves them through their states."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def _held(self, key: str, *, except_claim: str | None = None) -> Money:
        """What other live claims already hold, by trader code or by assessment id.

        Opening a claim asks against the trader's claims and amending or reopening one asks
        against the assessment's, but the rule about which states hold money is one rule.
        """
        claims = (
            self.repos.refunds.for_assessment(key)
            if key.startswith("asm_")
            else self.repos.refunds.for_trader(key)
        )
        return Money(
            sum(other.amount.cents for other in claims if other.id != except_claim and other.is_open)
        )

    def open_claim(self, assessment_id: str, *, amount: Money, reason: str) -> RefundClaim:
        """Claim back part or all of what the assessment was overpaid."""
        note = require_reason(
            reason, message="a refund claim needs a reason", **{"assessment": assessment_id}
        )
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        available = overpaid(self.repos, assessment.id)
        already = self._held(declaration.trader_id)
        left = claimable(available, already)
        require_positive(amount, what="refund claim")
        if amount.cents > left.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the claim is larger than the overpayment it would refund",
                details={
                    "declaration": declaration.number,
                    "overpaid": available.format(),
                    "already_claimed": already.format(),
                    "claimable": left.format(),
                },
            )
        return self.repos.refunds.create(
            assessment_id=assessment.id,
            trader_id=declaration.trader_id,
            amount=amount,
            reason=note,
        )

    def submit(self, claim_id: str) -> RefundClaim:
        return self._move(claim_id, RefundState.SUBMITTED)

    def approve(self, claim_id: str, *, note: str | None = None) -> RefundClaim:
        return self._move(claim_id, RefundState.APPROVED, note=note)

    def reject(self, claim_id: str, *, note: str) -> RefundClaim:
        reason = require_reason(note, message="a rejection needs a reason", **{"claim": claim_id})
        return self._move(claim_id, RefundState.REJECTED, note=reason)

    def pay(self, claim_id: str, *, reference: str) -> RefundClaim:
        paid_under = require_reason(
            reference,
            message="a refund payment needs the reference it was paid under",
            claim=claim_id,
        )
        return self._move(claim_id, RefundState.PAID, reference=paid_under)

    def withdraw(self, claim_id: str, *, note: str) -> RefundClaim:
        """Take a claim back before anybody decides it, with the reason it went.

        A claim opened against the wrong assessment, or one the trader asked to hold, has to be
        able to leave the queue without pretending the authority refused it: a rejection is a
        decision, and counting a withdrawal as one makes the refusal figures wrong.
        """
        reason = require_reason(
            note, message="withdrawing a claim needs the reason it was taken back", **{"claim": claim_id}
        )
        return self._move(claim_id, RefundState.WITHDRAWN, note=reason)

    def amend(self, claim_id: str, *, amount: Money, note: str) -> RefundClaim:
        """Correct a claim's amount while it is still open.

        A claim is written from a first reading of the file and the figure is often wrong: the
        overpayment is smaller than it looked, or the receipt that came in covered more than the
        claim asked for. Leaving it wrong means submitting a number the authority will bounce, or
        giving back less than the trader is owed. The correction is only possible while the claim
        is open - once it is with the authority the amount is theirs to decide - and the new figure
        is checked against the overpayment the same way a new claim is.
        """
        reason = require_reason(
            note, message="amending a claim needs the reason the amount changed", **{"claim": claim_id}
        )
        claim = self.repos.refunds.get(claim_id)
        if claim.state is not RefundState.OPEN:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"only an open claim can be amended; this one is {claim.state.value}",
                details={"claim": claim.id, "state": claim.state.value},
            )
        require_positive(amount, what="refund claim")
        available = overpaid(self.repos, claim.assessment_id)
        already = self._held(claim.assessment_id, except_claim=claim.id)
        left = claimable(available, already)
        if amount.cents > left.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the claim would be larger than the overpayment it refunds",
                details={
                    "claim": claim.id,
                    "overpaid": available.format(),
                    "already_claimed": already.format(),
                    "claimable": left.format(),
                },
            )
        updated = self.repos.refunds.set_amount(claim.id, amount)
        self.repos.session.record(
            "refund_claim",
            claim.id,
            "amend",
            {"amount_cents": amount.cents, "was_cents": claim.amount.cents, "note": reason},
        )
        return updated

    def reopen(self, claim_id: str, *, note: str) -> RefundClaim:
        """Put a withdrawn claim back in the queue once the file supports it again.

        A claim is withdrawn because something was missing - the payment receipt, the
        amended assessment, the trader's instruction - and the missing thing does arrive.
        Opening a second claim for the same money instead would leave two claims against one
        overpayment, and the first one would keep reading as taken back for ever. Only a
        withdrawal reopens: a rejection is the authority's decision, and putting it back in
        the queue would pretend nobody decided anything.

        The money is re-checked on the way in. The credit behind a withdrawn claim may have
        been spent on another charge while it sat out, so a claim that is no longer covered
        is refused rather than reopened into a queue that would refuse it again.
        """
        reason = require_reason(
            note, message="reopening a claim needs the reason it comes back", **{"claim": claim_id}
        )
        claim = self.repos.refunds.get(claim_id)
        if claim.state is not RefundState.WITHDRAWN:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"only a withdrawn claim reopens; this one is {claim.state.value}",
                details={"claim": claim.id, "state": claim.state.value},
            )
        available = overpaid(self.repos, claim.assessment_id)
        already = self._held(claim.assessment_id, except_claim=claim.id)
        left = claimable(available, already)
        if claim.amount.cents > left.cents:
            raise DutyloomError(
                ErrorCode.INVALID_MONEY,
                "the overpayment no longer covers this claim",
                details={
                    "claim": claim.id,
                    "amount": claim.amount.format(),
                    "available": available.format(),
                    "already_claimed": already.format(),
                },
            )
        return self._move(claim.id, RefundState.OPEN, note=reason)

    def listing(
        self, *, trader_id: str | None = None, state: RefundState | None = None, limit: int = 100
    ) -> list[dict[str, object]]:
        """Claims with the declaration behind each one and how long it has been open.

        The open list is a queue, and a queue without ages is a list of names: a claim submitted
        three weeks ago and one opened this morning look the same. Every claim carries its
        declaration and the days since it was opened, so the oldest can be chased first.
        """
        today = self.repos.today()
        rows: list[dict[str, object]] = []
        if state is None:
            # The queue is what still needs work: a paid, rejected or withdrawn claim is history,
            # and it only appears when its state is asked for by name.
            candidates = [
                claim for claim in self.repos.refunds.open_claims() if trader_id in (None, claim.trader_id)
            ]
        else:
            candidates = [
                claim for claim in self.repos.refunds.all(trader_id=trader_id) if claim.state is state
            ]
        for claim in candidates[:limit]:
            assessment = self.repos.assessments.get(claim.assessment_id)
            declaration = self.repos.declarations.get(assessment.declaration_id)
            opened_on = day_of(claim.opened_at, self.repos.session.timezone)
            rows.append(
                {
                    **claim.to_dict(),
                    "declaration": declaration.number,
                    "days_open": max(0, (today - opened_on).days),
                }
            )
        return rows

    def file_for(self, claim_id: str) -> RefundFile:
        """One claim with the overpayment behind it and how much of it is still free."""
        claim = self.repos.refunds.get(claim_id)
        assessment = self.repos.assessments.get(claim.assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        claimed = Money(
            sum(
                other.amount.cents
                for other in self.repos.refunds.for_assessment(claim.assessment_id)
                if other.state not in {RefundState.WITHDRAWN, RefundState.REJECTED}
            )
        )
        return RefundFile(
            claim=claim,
            declaration=declaration.number,
            trader=self.repos.traders.get(claim.trader_id).code,
            overpaid=overpaid(self.repos, claim.assessment_id),
            claimed=claimed,
            can_withdraw=claim.state in WITHDRAWABLE,
        )

    def _move(
        self, claim_id: str, target: RefundState, *, note: str | None = None, reference: str | None = None
    ) -> RefundClaim:
        claim = self.repos.refunds.get(claim_id)
        if target not in _NEXT[claim.state]:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"a claim in {claim.state.value} cannot become {target.value}",
                details={"claim": claim.id, "state": claim.state.value},
            )
        return self.repos.refunds.transition(claim.id, target, note=note, reference=reference)


__all__ = ["RefundFile", "RefundService", "overpaid"]
