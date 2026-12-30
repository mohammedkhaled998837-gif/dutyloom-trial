"""Drawback: refunding duty on goods that leave again.

Eligibility is narrow on purpose. The assessment must be paid, the claim must be
opened inside the configured window, the refund rate comes from configuration,
and a second claim against the same assessment is refused. Each check names what
failed, because a refused claim is a conversation with a trader.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.drawback import DrawbackClaim
from dutyloom.spec.enums import DeclarationState, DrawbackState
from dutyloom.store.drawback_repo import DrawbackDraft

CLAIMABLE_STATES = frozenset({DeclarationState.PAID, DeclarationState.RELEASED})
CLAIM_TRANSITIONS: dict[DrawbackState, frozenset[DrawbackState]] = {
    DrawbackState.DRAFT: frozenset(
        {DrawbackState.SUBMITTED, DrawbackState.REJECTED, DrawbackState.WITHDRAWN}
    ),
    DrawbackState.SUBMITTED: frozenset(
        {DrawbackState.APPROVED, DrawbackState.REJECTED, DrawbackState.WITHDRAWN}
    ),
    DrawbackState.APPROVED: frozenset({DrawbackState.PAID}),
    DrawbackState.REJECTED: frozenset(),
    DrawbackState.PAID: frozenset(),
    DrawbackState.WITHDRAWN: frozenset({DrawbackState.DRAFT}),
}
AMENDABLE_STATES = frozenset({DrawbackState.DRAFT, DrawbackState.SUBMITTED})


@dataclass(frozen=True)
class ClaimCheck:
    """One thing a claim has to satisfy before it is worth submitting."""

    name: str
    ok: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass(frozen=True)
class ClaimFile:
    """Everything known about one claim, with the checks the desk would run by hand.

    A claim can be open and still not worth submitting: the export reference was never
    written down, the assessment has since been refunded, the window has shut. Those are
    the questions a broker asks on the phone, so the file answers them in one place and
    says which one failed.
    """

    claim: DrawbackClaim
    trader: str
    declaration: str
    days_left: int
    checks: tuple[ClaimCheck, ...]

    @property
    def late(self) -> bool:
        return self.days_left < 0

    @property
    def ready(self) -> bool:
        return all(check.ok for check in self.checks)

    @property
    def failed(self) -> tuple[str, ...]:
        return tuple(check.name for check in self.checks if not check.ok)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.claim.to_dict(),
            "trader": self.trader,
            "declaration": self.declaration,
            "days_left": self.days_left,
            "late": self.late,
            "ready": self.ready,
            "failed": list(self.failed),
            "checks": [check.to_dict() for check in self.checks],
        }


@dataclass(frozen=True)
class ClaimDecision:
    """Whether a claim may be opened, and why not when it may not."""

    allowed: bool
    reason: str | None = None


class DrawbackService:
    """Opens drawback claims and moves them through approval."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def net_duty(self, assessment_id: str) -> Money:
        """Duty the broker still carries: charged, less what refunds gave back.

        A drawback claim on duty that has already been refunded would pay the same
        money out twice, once by the refund and once by the claim.
        """
        assessment = self.repos.assessments.get(assessment_id)
        refunded = Money(self.repos.refunds.paid_total_for(assessment.id))
        return Money(max(0, assessment.duty.cents - refunded.cents))

    def check(self, assessment_id: str) -> ClaimDecision:
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        if declaration.state not in CLAIMABLE_STATES:
            return ClaimDecision(
                allowed=False,
                reason=(
                    "duty can only be claimed back once it has been paid; "
                    f"the declaration is {declaration.state.value}"
                ),
            )
        if self.repos.drawback.for_assessment(assessment_id):
            return ClaimDecision(allowed=False, reason="a drawback claim already exists for this assessment")
        if assessment.duty.cents == 0:
            return ClaimDecision(allowed=False, reason="no duty was charged on this assessment")
        if self.net_duty(assessment_id).cents == 0:
            return ClaimDecision(
                allowed=False,
                reason="the duty on this assessment has already been refunded in full",
            )
        if self.repos.settings.drawback_settings().claim_rate.basis_points == 0:
            # A claim at 0% refunds nothing and still occupies the assessment: the next attempt is
            # refused as "a claim already exists", so the duty that could have been claimed is
            # buried behind a claim worth zero (docs/lessons.md). Refusing here leaves the
            # assessment claimable once the rate is set.
            return ClaimDecision(
                allowed=False,
                reason=(
                    "the drawback rate is 0%, so a claim would refund nothing; "
                    "set it with `dutyloom config set-drawback --rate ... --window-days ...`"
                ),
            )
        return ClaimDecision(allowed=True)

    def open_claim(self, assessment_id: str, *, export_reference: str | None = None) -> DrawbackClaim:
        decision = self.check(assessment_id)
        if not decision.allowed:
            raise DutyloomError(
                ErrorCode.DRAWBACK_INELIGIBLE,
                decision.reason or "the assessment is not eligible for drawback",
                details={"assessment_id": assessment_id},
            )
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        settings = self.repos.settings.drawback_settings()
        carried = self.net_duty(assessment_id)
        window_end = self.repos.session.clock.now() + timedelta(days=settings.window_days)
        return self.repos.drawback.create(
            DrawbackDraft(
                trader_id=declaration.trader_id,
                declaration_id=declaration.id,
                assessment_id=assessment.id,
                duty_paid=carried,
                claim_rate=settings.claim_rate,
                claim_amount=settings.claim_rate.apply(carried),
                window_end=window_end.isoformat(),
                export_reference=export_reference,
            )
        )

    def pay(self, claim_id: str) -> DrawbackClaim:
        """Pay a claim out, and put the money on the trader's account where it belongs.

        The claim says how much duty comes back; the payout is what the trader actually gets,
        so it is recorded against the assessment as money paid back - the same table the refund
        report, the month close and the assessment's own balance already read. Paying it in the
        drawback report alone left the trader's account untouched and the month's refunds short
        (defect 14).
        """
        claim = self.transition(claim_id, DrawbackState.PAID)
        reference = claim.export_reference or claim.id
        self.repos.refunds.record_payout(
            assessment_id=claim.assessment_id,
            trader_id=claim.trader_id,
            amount=claim.claim_amount,
            reason=f"drawback claim {claim.id} paid on re-export {reference}",
            reference=reference,
        )
        return claim

    def transition(self, claim_id: str, target: DrawbackState) -> DrawbackClaim:
        claim = self.repos.drawback.get(claim_id)
        allowed = CLAIM_TRANSITIONS[claim.state]
        if target not in allowed:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"a claim in {claim.state.value} cannot move to {target.value}",
                details={
                    "from": claim.state.value,
                    "to": target.value,
                    "allowed": sorted(state.value for state in allowed),
                },
            )
        now = self.repos.session.clock.now()
        if claim.state is DrawbackState.DRAFT and not claim.is_within_window(now):
            raise DutyloomError(
                ErrorCode.DRAWBACK_WINDOW_CLOSED,
                "the claim window for this assessment has closed",
                details={"window_end": claim.window_end.isoformat()},
            )
        return self.repos.drawback.set_state(claim_id, target)

    def amend_export_reference(self, claim_id: str, export_reference: str) -> DrawbackClaim:
        """Correct the re-export reference on a claim that has not been decided.

        The reference is typed off an export document by hand, so it is wrong sometimes, and a
        claim that names the wrong re-export is a claim that gets refused for the wrong reason.
        Only a claim still waiting on a decision can be corrected: once it is approved, paid or
        rejected the reference is part of what was decided.
        """
        reference = export_reference.strip()
        if not reference:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the export reference cannot be blank",
                details={"claim_id": claim_id},
            )
        claim = self.repos.drawback.get(claim_id)
        if claim.state not in AMENDABLE_STATES:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"a claim in {claim.state.value} cannot be corrected",
                details={
                    "claim_id": claim_id,
                    "state": claim.state.value,
                    "allowed": sorted(state.value for state in AMENDABLE_STATES),
                },
            )
        return self.repos.drawback.set_export_reference(claim_id, reference)

    def withdraw(self, claim_id: str) -> DrawbackClaim:
        """Take a claim back before anybody decides it.

        A claim filed against the wrong assessment, or one the trader asked to hold, has to be
        able to leave the queue without pretending it was refused. Withdrawn is its own state,
        so the refusal figures stay about refusals.
        """
        return self.transition(claim_id, DrawbackState.WITHDRAWN)

    def reopen(self, claim_id: str) -> DrawbackClaim:
        """Put a withdrawn claim back in the queue as a draft.

        A claim is withdrawn because something was missing or wrong, and the missing thing
        arrives: the re-export reference, the corrected assessment, the trader's go-ahead.
        Opening a second claim for the same assessment instead would leave two claims against
        one charge, and the first would read as taken back for ever.

        It comes back as a draft, not where it left: the window is checked again, and a claim
        whose window has closed cannot be refiled by this route. A rejection is not reopened -
        that is the authority's decision.
        """
        claim = self.repos.drawback.get(claim_id)
        if claim.state is not DrawbackState.WITHDRAWN:
            raise DutyloomError(
                ErrorCode.INVALID_TRANSITION,
                f"only a withdrawn claim reopens; this one is {claim.state.value}",
                details={"claim": claim.id, "state": claim.state.value},
            )
        return self.transition(claim.id, DrawbackState.DRAFT)

    def file_for(self, claim_id: str) -> ClaimFile:
        """One claim with the checks that decide whether it can still be filed."""
        claim = self.repos.drawback.get(claim_id)
        declaration = self.repos.declarations.get(claim.declaration_id)
        now = self.repos.session.clock.now()
        days_left = (
            day_of(claim.window_end, self.repos.session.timezone) - day_of(now, self.repos.session.timezone)
        ).days
        carried = self.net_duty(claim.assessment_id)
        checks = (
            ClaimCheck(
                name="window",
                ok=days_left >= 0,
                detail=(
                    f"the window shuts in {days_left} day(s)"
                    if days_left >= 0
                    else f"the window shut {abs(days_left)} day(s) ago"
                ),
            ),
            ClaimCheck(
                name="export_reference",
                ok=claim.export_reference is not None,
                detail=(
                    f"export reference {claim.export_reference}"
                    if claim.export_reference is not None
                    else "no export reference recorded, so the re-export cannot be shown"
                ),
            ),
            ClaimCheck(
                name="duty_cap",
                ok=claim.claim_amount.cents <= carried.cents,
                detail=(
                    f"claiming {claim.claim_amount.format(symbol='$')} against "
                    f"{carried.format(symbol='$')} of duty still carried"
                ),
            ),
            ClaimCheck(
                name="assessment_paid",
                ok=declaration.state in CLAIMABLE_STATES,
                detail=f"the declaration is {declaration.state.value}",
            ),
            ClaimCheck(
                name="claimable_state",
                ok=claim.state in {DrawbackState.DRAFT, DrawbackState.SUBMITTED, DrawbackState.APPROVED},
                detail=f"the claim is {claim.state.value}",
            ),
        )
        return ClaimFile(
            claim=claim,
            trader=self.repos.traders.get(claim.trader_id).code,
            declaration=declaration.number,
            days_left=days_left,
            checks=checks,
        )

    def expiring(self, days: int = 14) -> list[DrawbackClaim]:
        """Claims whose window closes soon, so the desk can act in time."""
        now = self.repos.session.clock.now()
        horizon = now + timedelta(days=days)
        return [
            claim
            for claim in self.repos.drawback.all(DrawbackState.DRAFT, limit=None)
            if now <= claim.window_end <= horizon
        ]
