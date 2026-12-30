"""One definition of a declaration's balance, and the rule that reads it.

Money math that lives in six places drifts in six directions. The rules are:

* what is owed is the assessment total, less allocations and active write-offs;
* a voided declaration owes nothing, whatever the arithmetic says;
* a reversed payment allocated nothing, because its allocations are removed when
  it is reversed;
* excess money stays as trader credit until allocated or returned.

Every report that shows a balance calls :func:`balance_for` or reads the same SQL
in :mod:`dutyloom.store.assessments_repo`, so two reports cannot disagree.

Late interest is the one money figure here that is *reported and never posted*: it is
computed from the balance, the rate and the days late, and it never enters the ledger.
Posting it would need its own credit row, its own reversal and its own line in the trial
balance, and a broker who has not decided to charge it should not have it in the books.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.assessments import Assessment
from dutyloom.spec.enums import AssessmentState, DeclarationState


def outstanding_cents(total: Money, settled: Money, *, voided: bool = False) -> Money:
    """What is still owed: the total less everything that reduced it, never below nothing.

    This is the one arithmetic behind "what is owed". A payment allocator, a plan and a report
    that each subtracted only the payments disagreed with the ledger about a charge that had been
    written off. Returning surplus cash does not settle any further duty.
    """
    if voided:
        return Money.zero()
    return Money(max(0, total.cents - settled.cents))


@dataclass(frozen=True)
class Balance:
    """What one assessment charged, what came back, and what is left."""

    total: Money
    paid: Money
    refunded: Money
    written_off: Money
    voided: bool

    @property
    def settled(self) -> Money:
        """Everything that has reduced the total, in one number."""
        return Money(self.paid.cents + self.written_off.cents)

    @property
    def outstanding(self) -> Money:
        return outstanding_cents(self.total, self.settled, voided=self.voided)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "refunded": self.refunded.format(symbol="$"),
            "written_off": self.written_off.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "voided": self.voided,
        }


DAYS_IN_YEAR = 365
BASIS_POINTS = 10_000


def late_interest_cents(outstanding_cents: int, *, rate_bp: int, days_late: int) -> int:
    """Interest on one balance, in whole cents, rounded down.

    Simple interest on the amount still owed, for the days it has been late: no
    compounding, because a figure that grows on itself is a decision about the trader's
    account rather than a report about it.
    """
    if outstanding_cents <= 0 or rate_bp <= 0 or days_late <= 0:
        return 0
    return outstanding_cents * rate_bp * days_late // (BASIS_POINTS * DAYS_IN_YEAR)


def days_late(*, due_on: date, today: date, grace_days: int = 0) -> int:
    """Days past the due date once the grace period is used up, never negative."""
    start = due_on + timedelta(days=grace_days)
    return max(0, (today - start).days)


def unpaid_layers(
    repos: Repos, assessment: Assessment, outstanding: Money | None = None
) -> list[tuple[datetime, int]]:
    """Oldest first. Read only through the version that stood at the requested close.

    Each increase starts a layer. A decrease trims the newest principal first.
    Settlements consume the oldest principal, leaving the newest outstanding cents.
    """
    if outstanding is None:
        outstanding = balance_for(repos, assessment).outstanding
    versions = repos.assessments.versions(assessment.declaration_id)
    layers: list[tuple[datetime, int]] = []
    previous = 0
    for version in versions:
        if version.version > assessment.version:
            break
        delta = version.total.cents - previous
        previous = version.total.cents
        if delta > 0:
            at = version.created_at
            if len(versions) == 1:
                lodged = repos.declarations.get(assessment.declaration_id).lodged_at
                if lodged is not None:
                    at = min(lodged, at)
            layers.append((at, delta))
        while delta < 0:
            at, cents = layers.pop()
            delta += cents
            if delta > 0:
                layers.append((at, delta))
    left = outstanding.cents
    unpaid = []
    for at, cents in reversed(layers):
        if left <= 0:
            break
        unpaid.append((at, min(cents, left)))
        left -= cents
    return unpaid[::-1]


def oldest_unpaid(repos: Repos, assessment: Assessment, outstanding: Money) -> datetime:
    layers = unpaid_layers(repos, assessment, outstanding)
    return layers[0][0] if layers else assessment.created_at


def interest_for(
    repos: Repos,
    assessment: Assessment,
    *,
    due_on: date | None = None,
    as_of: date | None = None,
    respect_waiver: bool = True,
    outstanding: Money | None = None,
) -> Money:
    """The interest a balance has run up by ``as_of``, at the configured rate.

    The due date is passed in rather than guessed: an assessment with a payment plan is
    late against its instalments, one without is late against lodgement, and the caller
    knows which of those it is looking at. An active waiver or an open dispute answers zero,
    because the decision not to charge - by the broker or by the argument itself - is what
    the reports have to obey; a caller that wants the figure the waiting cost anyway passes
    ``respect_waiver=False``.
    """
    today = as_of or repos.today()
    if respect_waiver and repos.waivers.active_for(assessment.id) is not None:
        return Money.zero()
    if respect_waiver and repos.disputes.open_for(assessment.id) is not None:
        # A charge under argument does not run up interest: charging for the wait would
        # punish the trader for asking the question the dispute exists to settle.
        return Money.zero()
    settings_rate = repos.settings.late_interest_rate()
    grace = repos.settings.late_grace_days()
    total = 0
    for at, cents in unpaid_layers(repos, assessment, outstanding):
        due = due_on or day_of(at, repos.session.timezone)
        late = days_late(due_on=due, today=today, grace_days=grace)
        total += late_interest_cents(cents, rate_bp=settings_rate.basis_points, days_late=late)
    return Money(total)


def balance_for(repos: Repos, assessment: Assessment) -> Balance:
    """Read the balance of one assessment from the ledger of record."""
    declaration = repos.declarations.get(assessment.declaration_id)
    voided = assessment.state is AssessmentState.VOID or declaration.state is DeclarationState.VOID
    return Balance(
        total=assessment.total,
        paid=Money(repos.assessments.allocated_total(assessment.id)),
        refunded=Money(repos.refunds.paid_total_for(assessment.id)),
        # A write-off only reduces the charge by what is still abandoned: money that
        # arrives afterwards is a recovery, and it comes in as the payment it is.
        written_off=Money(repos.write_offs.unrecovered_for(assessment.id)),
        voided=voided,
    )
