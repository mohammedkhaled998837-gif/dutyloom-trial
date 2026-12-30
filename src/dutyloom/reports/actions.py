"""One list of everything waiting on a person.

A broker does not work from six reports. Licences lapse, bonds expire, instalments
fall due, refunds sit approved and unpaid, declarations wait under inspection - and
each of those lives in a different table with a different shape. This puts them in
one list, ordered by how soon they bite, with a priority that says whether the item
stops a shipment or only costs money.

The list is derived, never stored: it is a view over the ledger's own state, so it
cannot fall out of date with the records behind it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.staleness import STALE_DECLARATION_DAYS, stale_declarations
from dutyloom.money import Money
from dutyloom.reports.transit import CLOSING_DAYS
from dutyloom.spec.common import text_of
from dutyloom.spec.enums import BondState, DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.traders_repo import TraderFilter

LICENCE_WARNING_DAYS = 30

#: Money held this long has stopped being "on account" and become a refund somebody
#: owes the client. The number is a default, not a rule of law: a broker that agrees
#: net-60 terms can argue with it, which is why it is a named constant.
CREDIT_WARNING_DAYS = 90
BOND_WARNING_DAYS = 30


class Priority(str, Enum):
    """How soon an item bites."""

    BLOCKING = "blocking"
    DUE_SOON = "due_soon"
    ROUTINE = "routine"

    @property
    def rank(self) -> int:
        return {Priority.BLOCKING: 0, Priority.DUE_SOON: 1, Priority.ROUTINE: 2}[self]


@dataclass(frozen=True)
class Action:
    """One thing to do, and why it is on the list."""

    kind: str
    reference: str
    priority: Priority
    due_on: date | None
    amount: Money | None
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "reference": self.reference,
            "priority": self.priority.value,
            "due_on": self.due_on.isoformat() if self.due_on else "",
            "amount": self.amount.format(symbol="$") if self.amount else "",
            "detail": self.detail,
        }


@dataclass(frozen=True)
class ActionList:
    """Everything waiting, ordered by priority and then by date."""

    rows: tuple[Action, ...]
    as_of: date

    @property
    def blocking(self) -> tuple[Action, ...]:
        return tuple(row for row in self.rows if row.priority is Priority.BLOCKING)

    @property
    def by_kind(self) -> list[dict[str, Any]]:
        """One row per kind of work, with how many and how much money it carries."""
        grouped: dict[str, list[Action]] = {}
        for row in self.rows:
            grouped.setdefault(row.kind, []).append(row)
        rows: list[dict[str, Any]] = []
        for kind, members in grouped.items():
            money = Money(sum(row.amount.cents for row in members if row.amount is not None))
            rows.append(
                {
                    "kind": kind,
                    "count": len(members),
                    "blocking": sum(1 for row in members if row.priority is Priority.BLOCKING),
                    "amount": money.format(symbol="$"),
                }
            )
        rows.sort(key=lambda row: (-len(grouped[text_of(row, "kind")]), text_of(row, "kind")))
        return rows

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "count": len(self.rows),
            "blocking": len(self.blocking),
            "rows": [row.to_dict() for row in self.rows],
        }


def _sort(rows: list[Action]) -> tuple[Action, ...]:
    return tuple(sorted(rows, key=lambda row: (row.priority.rank, row.due_on or date.max, row.reference)))


def build(repos: Repos, *, now: datetime | None = None) -> ActionList:
    """Collect every open item into one ordered list."""
    moment = now or repos.session.clock.now()
    # The list is worked on the desk's day: an item due today in Cairo is not due tomorrow
    # because UTC has not reached midnight.
    today = day_of(moment, repos.session.timezone)
    rows: list[Action] = []
    rows.extend(_licences(repos, today))
    rows.extend(_bonds(repos, moment))
    for movement in repos.billing.open_transits():
        overdue = movement.is_overdue(moment)
        if overdue or movement.days_left(moment, repos.session.timezone) <= CLOSING_DAYS:
            rows.append(
                Action(
                    "transit_overdue" if overdue else "transit_due",
                    movement.id,
                    Priority.BLOCKING if overdue else Priority.DUE_SOON,
                    day_of(movement.deadline_at, repos.session.timezone),
                    None,
                    f"{movement.destination} due {movement.deadline_at.isoformat()}",
                )
            )
    rows.extend(_instalments(repos, today))
    rows.extend(_refunds(repos))
    rows.extend(_holds(repos, today))
    rows.extend(_lapsed_waivers(repos, today))
    rows.extend(_stale_declarations(repos, moment))
    rows.extend(_abandoned(repos))
    rows.extend(_stale_credit(repos, today))
    rows.extend(_disputes(repos))
    return ActionList(rows=_sort(rows), as_of=today)


def _abandoned(repos: Repos) -> list[Action]:
    """Debts written off on an account that is holding the client's money.

    Money on account beside an abandoned balance is either a refund somebody owes the
    client or a write-off that should never have happened: a person has to look at it,
    and this list is where a person looks.
    """
    rows: list[Action] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        credit = repos.billing.credit_balance(trader.id)
        if credit.cents <= 0:
            continue
        abandoned = sum(
            repos.write_offs.unrecovered_for(assessment.id)
            for assessment in repos.assessments.written_off(trader.id)
        )
        if abandoned <= 0:
            continue
        rows.append(
            Action(
                kind="credit_beside_abandoned_debt",
                reference=trader.code,
                priority=Priority.DUE_SOON,
                due_on=None,
                amount=Money(credit.cents),
                detail=(
                    f"{trader.code} holds {Money(credit.cents).format(symbol='$')} of credit "
                    f"while {Money(abandoned).format(symbol='$')} is written off"
                ),
            )
        )
    return rows


def _stale_credit(repos: Repos, today: date) -> list[Action]:
    """Money held longer than a client would tolerate without asking for it back.

    A credit is the broker's own liability and nothing about it is overdue, so it sits
    until somebody notices - and the person who notices is the client, usually by
    asking. This is the list that makes the broker notice first.
    """
    rows: list[Action] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        credit = repos.billing.credit_balance(trader.id)
        if credit.cents <= 0:
            continue
        oldest = 0
        for payment in repos.billing.payments(trader.id, limit=None):
            if repos.billing.unallocated(payment.id).cents <= 0:
                continue
            oldest = max(oldest, (today - day_of(payment.received_at, repos.session.timezone)).days)
        if oldest < CREDIT_WARNING_DAYS:
            continue
        rows.append(
            Action(
                kind="credit_held_too_long",
                reference=trader.code,
                priority=Priority.ROUTINE,
                due_on=None,
                amount=credit,
                detail=(f"{trader.code} has held {credit.format(symbol='$')} of credit for {oldest} days"),
            )
        )
    return rows


def _disputes(repos: Repos) -> list[Action]:
    """Every charge the client is arguing about, waiting on somebody to answer."""
    rows: list[Action] = []
    for dispute in repos.disputes.all_open():
        assessment = repos.assessments.get(dispute.assessment_id)
        declaration = repos.declarations.get(assessment.declaration_id)
        rows.append(
            Action(
                kind="dispute_open",
                reference=declaration.number,
                priority=Priority.DUE_SOON,
                due_on=None,
                amount=assessment.total,
                detail=f"{declaration.number}: {dispute.reason}",
            )
        )
    return rows


def _licences(repos: Repos, today: date) -> list[Action]:
    horizon = today + timedelta(days=LICENCE_WARNING_DAYS)
    rows: list[Action] = []
    for licence in repos.licences.all(limit=None):
        expired = licence.is_expired(today)
        if licence.period.end > horizon or licence.is_revoked:
            continue
        if expired and not repos.licences.covers_open(licence):
            continue
        rows.append(
            Action(
                kind="licence_expired" if expired else "licence_expiring",
                reference=licence.reference,
                priority=Priority.BLOCKING,
                due_on=licence.period.end,
                amount=None,
                detail=f"{licence.authority} licence ends {licence.period.end.isoformat()}",
            )
        )
    return rows


def _bonds(repos: Repos, moment: datetime) -> list[Action]:
    today = day_of(moment, repos.session.timezone)
    horizon = today + timedelta(days=BOND_WARNING_DAYS)
    rows: list[Action] = []
    for bond in repos.billing.bonds(limit=None):
        expired = bond.expired_at(moment)
        if bond.state is BondState.CLOSED:
            continue
        if expired and not (bond.used.cents or repos.billing.open_transits_for_bond(bond.id)):
            continue
        end = day_of(bond.valid_until, repos.session.timezone)
        if end > horizon:
            continue
        rows.append(
            Action(
                kind="bond_expired" if expired else "bond_expiring",
                reference=bond.reference,
                priority=Priority.BLOCKING,
                due_on=end,
                amount=bond.limit,
                detail=f"{bond.kind.value} bond ends {end.isoformat()}",
            )
        )
    return rows


def _instalments(repos: Repos, today: date) -> list[Action]:
    rows: list[Action] = []
    for number, assessment_id in repos.plans.needing_replacement():
        balance = repos.assessments.remaining_cents(assessment_id)
        if balance > 0:
            rows.append(
                Action(
                    kind="plan_needed",
                    reference=number,
                    priority=Priority.DUE_SOON,
                    due_on=None,
                    amount=Money(balance),
                    detail=f"{number} needs a new payment plan after reassessment",
                )
            )
    for plan in repos.plans.all_open():
        for instalment in plan.overdue(today):
            rows.append(
                Action(
                    kind="instalment_overdue",
                    reference=f"{plan.id}/{instalment.sequence}",
                    priority=Priority.BLOCKING,
                    due_on=instalment.due_on,
                    amount=instalment.outstanding,
                    detail=f"instalment {instalment.sequence} of plan {plan.id} is late",
                )
            )
    return rows


def _refunds(repos: Repos) -> list[Action]:
    return [
        Action(
            kind=f"refund_{claim.state.value}",
            reference=claim.id,
            priority=Priority.ROUTINE,
            due_on=None,
            amount=claim.amount,
            detail=claim.reason,
        )
        for claim in repos.refunds.open_claims()
    ]


def _holds(repos: Repos, today: date) -> list[Action]:
    """Holds, and the ones that have run past the review window.

    A hold inside its window is due-soon work: somebody is looking at it. A hold past the
    window is blocking work - the goods have stopped, the money is committed and nobody has
    reviewed it - so the row says how many days over it is rather than repeating the reason.
    """
    rows: list[Action] = []
    review_days = repos.settings.hold_review_days()
    for declaration in repos.declarations.all(DeclarationFilter(state=DeclarationState.ON_HOLD, limit=None)):
        held_on = day_of(declaration.held_at, repos.session.timezone) if declaration.held_at else today
        review_by = held_on + timedelta(days=review_days)
        overdue = max(0, (today - review_by).days)
        reason = declaration.hold_reason or "under inspection"
        rows.append(
            Action(
                kind="declaration_hold_overdue" if overdue else "declaration_on_hold",
                reference=declaration.number,
                priority=Priority.BLOCKING if overdue else Priority.DUE_SOON,
                due_on=review_by if overdue else held_on,
                amount=None,
                detail=(
                    f"held {overdue} day{'s' if overdue != 1 else ''} past review: {reason}"
                    if overdue
                    else reason
                ),
            )
        )
    return rows


def _lapsed_waivers(repos: Repos, today: date) -> list[Action]:
    """Waivers that ran out, so somebody either renews the decision or tells the trader."""
    return [
        Action(
            kind="waiver_lapsed",
            reference=repos.declarations.get(waiver.declaration_id).number,
            priority=Priority.DUE_SOON,
            due_on=waiver.expires_on,
            amount=None,
            detail=f"interest waiver lapsed: {waiver.reason}",
        )
        for waiver in repos.waivers.expired(on=today)
    ]


def _stale_declarations(repos: Repos, now: datetime) -> list[Action]:
    return [
        Action(
            kind=f"declaration_{row.state.value}",
            reference=row.declaration.number,
            priority=Priority.ROUTINE,
            due_on=row.since,
            amount=None,
            detail=f"in {row.state.value} since {row.since.isoformat()}",
        )
        for row in stale_declarations(repos, now)
    ]


__all__ = [
    "BOND_WARNING_DAYS",
    "CREDIT_WARNING_DAYS",
    "LICENCE_WARNING_DAYS",
    "STALE_DECLARATION_DAYS",
    "Action",
    "ActionList",
    "Priority",
    "build",
]
