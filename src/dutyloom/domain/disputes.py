"""Opening and settling an argument about a charge.

The rules are small and all of them are about not conceding: a dispute needs a reason and
an actor, one charge cannot be disputed twice at once, a settlement needs the words that
settled it, and while a dispute is open the balance cannot be written off - abandoning a
debt somebody is arguing about concedes the argument without having it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.refunds import RefundService
from dutyloom.domain.validation import require_reason
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger.balances import balance_for
from dutyloom.money import Money
from dutyloom.spec.disputes import Dispute, DisputeNote
from dutyloom.spec.refunds import RefundClaim


@dataclass(frozen=True)
class DisputeFile:
    """One dispute with the charge behind it and the money that came out of it."""

    dispute: Dispute
    declaration: str
    trader: str
    duty: Money
    balance: Money
    refund: RefundClaim | None
    days_open: int

    @property
    def can_reopen(self) -> bool:
        return not self.dispute.is_open and self.refund is None

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.dispute.to_dict(),
            "declaration": self.declaration,
            "trader": self.trader,
            "duty": self.duty.format(symbol="$"),
            "balance": self.balance.format(symbol="$"),
            "refund": None if self.refund is None else self.refund.to_dict(),
            "days_open": self.days_open,
            "can_reopen": self.can_reopen,
        }


class DisputeService:
    """Opens, settles and reads disputes."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def open(self, assessment_id: str, *, reason: str) -> Dispute:
        note = require_reason(
            reason, message="a dispute needs the reason the client gave", **{"assessment": assessment_id}
        )
        assessment = self.repos.assessments.get(assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        return self.repos.disputes.open(
            assessment_id=assessment.id,
            trader_id=declaration.trader_id,
            reason=note,
            actor=self.repos.actor,
        )

    def reopen(self, dispute_id: str, *, reason: str) -> Dispute:
        """Put a closed argument back on the desk when the client comes back to it.

        A dispute closed with a refund behind it stays closed: the money already went back, so
        what the client has is a new argument about a new number, not this one resumed.
        """
        note = require_reason(
            reason, message="reopening a dispute needs the reason it came back", **{"dispute": dispute_id}
        )
        dispute = self.repos.disputes.get(dispute_id)
        refunds = self.repos.refunds.for_assessment(dispute.assessment_id)
        if refunds:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this dispute was settled with a refund, so it cannot be reopened",
                details={"dispute": dispute_id, "refund": refunds[0].id},
            )
        return self.repos.disputes.reopen(dispute_id, reason=note)

    def listing(
        self, *, trader_id: str | None = None, open_only: bool = True, limit: int = 100
    ) -> list[dict[str, object]]:
        """Disputes with the declaration behind each one and how long it has been open.

        A dispute queue without ages is a list of names: one raised this morning and one that has
        been sitting for a month look the same, and the second is the one the trader is angry
        about. Each row carries its declaration and the days since it was opened.
        """
        today = self.repos.today()
        source = (
            self.repos.disputes.for_trader(trader_id) if trader_id is not None else self.repos.disputes.all()
        )
        rows: list[dict[str, object]] = []
        for dispute in source:
            if open_only and not dispute.is_open:
                continue
            declaration = self.repos.declarations.get(
                self.repos.assessments.get(dispute.assessment_id).declaration_id
            )
            rows.append(
                {
                    **dispute.to_dict(),
                    "declaration": declaration.number,
                    "days_open": max(
                        0, (today - day_of(dispute.opened_at, self.repos.session.timezone)).days
                    ),
                }
            )
        return rows[:limit]

    def file_for(self, dispute_id: str) -> DisputeFile:
        """One dispute with the numbers somebody needs before deciding what to do with it."""
        dispute = self.repos.disputes.get(dispute_id)
        assessment = self.repos.assessments.get(dispute.assessment_id)
        declaration = self.repos.declarations.get(assessment.declaration_id)
        refunds = self.repos.refunds.for_assessment(assessment.id)
        now = self.repos.session.clock.now()
        end = dispute.resolved_at or now
        return DisputeFile(
            dispute=dispute,
            declaration=declaration.number,
            trader=self.repos.traders.get(dispute.trader_id).code,
            duty=assessment.duty,
            balance=balance_for(
                self.repos, self.repos.assessments.latest_unchanged(assessment.id)
            ).outstanding,
            refund=refunds[0] if refunds else None,
            days_open=(
                day_of(end, self.repos.session.timezone)
                - day_of(dispute.opened_at, self.repos.session.timezone)
            ).days,
        )

    def add_note(self, dispute_id: str, *, note: str) -> DisputeNote:
        """Record one thing said about a dispute: the authority's letter, the client's answer.

        A dispute is settled by an argument, and the argument is the file: what the authority
        wrote, what the trader answered, when the sample was taken. Without it the resolution
        is a sentence nobody can check. A note may only be added while the dispute is open -
        the resolution is the last word on that argument, and anything arriving afterwards is
        a new dispute rather than a footnote on a closed one.
        """
        body = require_reason(note, message="a note needs something said", **{"dispute": dispute_id})
        dispute = self.repos.disputes.get(dispute_id)
        if not dispute.is_open:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                "this dispute is settled, so the argument is closed; open a new dispute instead",
                details={"dispute": dispute.id, "state": dispute.state.value},
            )
        return self.repos.disputes.add_note(dispute.id, body=body, actor=self.repos.session.actor)

    def trail(self, dispute_id: str) -> dict[str, object]:
        """The whole argument on one dispute: how it opened, what was said, how it ended."""
        file = self.file_for(dispute_id)
        notes = self.repos.disputes.notes(dispute_id)
        rows: list[dict[str, object]] = [
            {
                "kind": "opened",
                "at": file.dispute.opened_at.isoformat(),
                "actor": file.dispute.opened_by,
                "body": file.dispute.reason,
            }
        ]
        rows.extend({"kind": "note", **note.to_dict()} for note in notes)
        if file.dispute.resolved_at is not None:
            rows.append(
                {
                    "kind": "settled",
                    "at": file.dispute.resolved_at.isoformat(),
                    "actor": file.dispute.state.value,
                    "body": file.dispute.resolution or "",
                }
            )
        return {
            "dispute": file.dispute.id,
            "declaration": file.declaration,
            "trader": file.trader,
            "state": file.dispute.state.value,
            "notes": len(notes),
            "days_open": file.days_open,
            "rows": rows,
        }

    def settle(
        self,
        dispute_id: str,
        *,
        resolution: str,
        withdrawn: bool = False,
        refund: Money | None = None,
    ) -> tuple[Dispute, RefundClaim | None]:
        note = require_reason(
            resolution, message="closing a dispute needs the words that closed it", **{"dispute": dispute_id}
        )
        dispute = self.repos.disputes.settle(dispute_id, resolution=note, withdrawn=withdrawn)
        if refund is None:
            return dispute, None
        if withdrawn:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "a withdrawn dispute refunds nothing: the client dropped the argument",
                details={"dispute": dispute_id},
            )
        # Settling in the client's favour is the point at which money goes back, and it is
        # one act: a resolution that leaves the refund to be opened separately is a
        # resolution somebody forgets to finish.
        claim = RefundService(self.repos).open_claim(
            dispute.assessment_id,
            amount=refund,
            reason=f"dispute settled: {note}",
        )
        return dispute, claim


__all__ = ["DisputeService"]
