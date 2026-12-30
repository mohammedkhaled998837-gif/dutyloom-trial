"""Everything that needs a human today.

The exception report is the desk's morning list: declarations that have sat
assessed without release, bonds that expired, bonded movements past their
deadline, and drawback windows about to close. Each item carries the identifier a
person needs to act on it, never a summary that has lost the reference.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import FIRST_INSTANT, day_of, day_window, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.domain.staleness import stale_declarations
from dutyloom.ledger.balances import balance_for, interest_for
from dutyloom.money import Money
from dutyloom.spec.common import text_of
from dutyloom.spec.enums import DeclarationState, DrawbackState, TransitState
from dutyloom.store.declarations_repo import DeclarationFilter

#: The row an exception lands in when nothing on it names a trader.
UNATTRIBUTED = "unattributed"

DRAWBACK_WARNING_DAYS = 14


@dataclass(frozen=True)
class Exception_:
    """One thing to look at."""

    kind: str
    reference: str
    detail: str
    amount: str | None = None
    trader: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "reference": self.reference,
            "detail": self.detail,
            "amount": self.amount,
            "trader": self.trader,
        }


@dataclass(frozen=True)
class TraderQueue:
    """One trader's share of the desk's morning list."""

    trader: str
    count: int
    kinds: tuple[str, ...]
    references: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "count": self.count,
            "kinds": list(self.kinds),
            "references": list(self.references),
        }


@dataclass(frozen=True)
class ExceptionReport:
    """The full list, grouped by kind in the order the desk works through it."""

    items: tuple[Exception_, ...]

    def of_kind(self, kind: str) -> list[Exception_]:
        return [item for item in self.items if item.kind == kind]

    @property
    def by_kind(self) -> list[dict[str, Any]]:
        """The list folded into one row per kind, biggest pile first.

        A queue with forty instalment rows and one lapsed waiver is not forty times the work:
        the grouping is what tells a broker which problem to fix at the source.
        """
        grouped: dict[str, list[Exception_]] = {}
        for item in self.items:
            grouped.setdefault(item.kind, []).append(item)
        rows: list[dict[str, Any]] = [
            {
                "kind": kind,
                "count": len(members),
                "references": [member.reference for member in members[:5]],
            }
            for kind, members in grouped.items()
        ]
        rows.sort(key=lambda row: (-len(grouped[text_of(row, "kind")]), text_of(row, "kind")))
        return rows

    @property
    def by_trader(self) -> tuple[TraderQueue, ...]:
        """The list folded per trader, the busiest queue first."""
        return by_trader(self.items)

    def to_dict(self) -> dict[str, Any]:
        kinds: dict[str, int] = {}
        for item in self.items:
            kinds[item.kind] = kinds.get(item.kind, 0) + 1
        return {
            "counts": kinds,
            "items": [item.to_dict() for item in self.items],
            "traders": [row.to_dict() for row in self.by_trader],
        }


def _code(repos: Repos, trader_id: str) -> str:
    """The trader's code, for the row that says whose problem this is."""
    return repos.traders.get(trader_id).code


def by_trader(items: tuple[Exception_, ...] | list[Exception_]) -> tuple[TraderQueue, ...]:
    """Fold the exception list per trader, the one with the most to deal with first.

    The list is worked through one item at a time, and most of those items belong to a trader
    who is waiting on the answer. ``kinds`` names what is wrong with their files rather than how
    many of each, because two holds and a lapsed waiver is a conversation, not three tickets.
    An item whose trader is unknown keeps a row of its own under ``unattributed`` rather than
    being dropped: a bond with no trader is itself a thing to look at.
    """
    buckets: dict[str, list[Exception_]] = {}
    for item in items:
        buckets.setdefault(item.trader or UNATTRIBUTED, []).append(item)
    rows = [
        TraderQueue(
            trader=trader,
            count=len(members),
            kinds=tuple(sorted({member.kind for member in members})),
            references=tuple(member.reference for member in members[:5]),
        )
        for trader, members in buckets.items()
    ]
    return tuple(sorted(rows, key=lambda row: (-row.count, row.trader)))


def build(
    repos: Repos,
    *,
    now: datetime | None = None,
    min_interest: Money | None = None,
) -> ExceptionReport:
    moment = now or repos.session.clock.now()
    items: list[Exception_] = []
    items.extend(_stale_declarations(repos, moment))
    items.extend(_held_declarations(repos, moment))
    items.extend(_overdue_instalments(repos, moment))
    items.extend(_interest_due(repos, moment, min_interest=min_interest or Money.zero()))
    items.extend(_lapsed_waivers(repos, moment))
    items.extend(_open_refund_claims(repos, moment))
    items.extend(_expired_bonds(repos, moment))
    items.extend(_overdue_transits(repos, moment))
    items.extend(_closing_drawbacks(repos, moment))
    items.extend(_zero_duty_assessments(repos, moment))
    return ExceptionReport(items=tuple(items))


def _zero_duty_assessments(repos: Repos, now: datetime) -> list[Exception_]:
    """Assessments that charged nothing on goods worth something, newest first.

    A heading with no rate used to be stored as zero and cleared a ten-thousand shipment for
    nothing without a word (defect 18). The rate is now asked for, and an exemption is written as
    one - this is the net under that: whatever route a free charge arrives by, the desk sees it
    beside the holds and the lapsed waivers rather than in a shipment that has already moved.
    """
    items: list[Exception_] = []
    assessments = repos.assessments.finalised_in_window(
        start=FIRST_INSTANT, end=day_window(day_of(now, repos.session.timezone), repos.session.timezone)[1]
    )
    for assessment in assessments:
        if assessment.total.cents != 0 or assessment.customs_value.cents <= 0:
            continue
        declaration = repos.declarations.get(assessment.declaration_id)
        if declaration.state is DeclarationState.VOID:
            continue
        items.append(
            Exception_(
                kind="zero_duty_assessment",
                reference=declaration.number,
                detail=(
                    f"charged nothing on {assessment.customs_value.format(symbol='$')} of goods: "
                    "an exemption, or a heading with no rate"
                ),
                amount=assessment.customs_value.format(symbol="$"),
                trader=_code(repos, declaration.trader_id),
            )
        )
    return items


def _held_declarations(repos: Repos, now: datetime) -> list[Exception_]:
    """Every declaration sitting under an inspection hold, oldest first.

    A hold is not an error, but it is the one thing that stops a shipment moving
    while the clock runs, so it belongs on the list a broker works through.
    """
    items: list[Exception_] = []
    for declaration in repos.declarations.all(DeclarationFilter(state=DeclarationState.ON_HOLD, limit=None)):
        held_for = (
            elapsed_days(declaration.held_at, now, repos.session.timezone) if declaration.held_at else 0
        )
        items.append(
            Exception_(
                kind="declaration_on_hold",
                reference=declaration.number,
                detail=f"held {held_for} day(s): {declaration.hold_reason or 'no reason recorded'}",
                trader=_code(repos, declaration.trader_id),
            )
        )
    return items


def _open_refund_claims(repos: Repos, now: datetime) -> list[Exception_]:
    """Claims for money the authority still owes the broker.

    A refund that has been approved and not paid is money sitting with someone
    else, so it belongs on the list a broker works through.
    """
    items: list[Exception_] = []
    for claim in repos.refunds.open_claims():
        age = elapsed_days(claim.opened_at, now, repos.session.timezone)
        items.append(
            Exception_(
                kind="refund_open",
                reference=claim.id,
                detail=(
                    f"{claim.amount.format(symbol='$')} {claim.state.value} for {age} day(s): {claim.reason}"
                ),
                trader=_code(repos, claim.trader_id),
            )
        )
    return items


def _overdue_instalments(repos: Repos, now: datetime) -> list[Exception_]:
    """Instalments on an open plan whose due date has passed unpaid.

    This is the money a broker has promised and not sent, so it belongs on the same
    list as the paperwork: one queue, not two.
    """
    items: list[Exception_] = []
    today = day_of(now, repos.session.timezone)
    for plan in repos.plans.all_open():
        for instalment in plan.overdue(today):
            days = (today - instalment.due_on).days
            items.append(
                Exception_(
                    kind="instalment_overdue",
                    reference=plan.id,
                    detail=(
                        f"instalment {instalment.sequence} due {instalment.due_on.isoformat()} "
                        f"({days} day(s) late), {instalment.outstanding.format(symbol='$')} owing"
                    ),
                    trader=_code(
                        repos,
                        repos.declarations.get(
                            repos.assessments.get(plan.assessment_id).declaration_id
                        ).trader_id,
                    ),
                )
            )
    return items


def _interest_due(repos: Repos, now: datetime, *, min_interest: Money) -> list[Exception_]:
    """Unpaid balances that have run up interest worth chasing.

    Interest is reported, never posted, so nothing else in the ledger will ever mention it:
    without a row here the only way to find a balance that has been late long enough to
    matter is to run the aging report and read every line.
    """
    items: list[Exception_] = []
    for assessment in repos.assessments.outstanding():
        balance = balance_for(repos, assessment)
        if balance.outstanding.cents == 0:
            continue
        declaration = repos.declarations.get(assessment.declaration_id)
        lodged = declaration.lodged_at or declaration.created_at
        # Interest runs in days on the desk's calendar: a declaration lodged at 22:00 in Cairo
        # is a day old the next morning, not the day after that.
        due_on = day_of(lodged, repos.session.timezone)
        interest = interest_for(repos, assessment, due_on=due_on, as_of=day_of(now, repos.session.timezone))
        if repos.disputes.open_for(assessment.id) is not None:
            continue
        if repos.waivers.active_for(assessment.id) is not None:
            # Waived interest is a decision already taken: it is not work for anybody.
            continue
        if interest.cents < max(1, min_interest.cents):
            continue
        items.append(
            Exception_(
                kind="interest_due",
                reference=declaration.number,
                detail=(
                    f"{interest.format(symbol='$')} of interest on "
                    f"{balance.outstanding.format(symbol='$')} still owed"
                ),
                amount=interest.format(symbol="$"),
                trader=_code(repos, declaration.trader_id),
            )
        )
    return items


def _lapsed_waivers(repos: Repos, now: datetime) -> list[Exception_]:
    """Waivers that ran out on their own date.

    The charge quietly started again and nobody told the trader, which is the one thing a
    goodwill decision must not do: either the waiver is renewed or the trader hears about it.
    """
    items: list[Exception_] = []
    for waiver in repos.waivers.expired(on=day_of(now, repos.session.timezone)):
        declaration = repos.declarations.get(waiver.declaration_id)
        items.append(
            Exception_(
                kind="waiver_lapsed",
                reference=declaration.number,
                detail=(
                    f"interest waiver lapsed on {waiver.expires_on.isoformat()} ({waiver.reason})"
                    if waiver.expires_on
                    else f"interest waiver lapsed ({waiver.reason})"
                ),
                trader=_code(repos, declaration.trader_id),
            )
        )
    return items


def _stale_declarations(repos: Repos, now: datetime) -> list[Exception_]:
    return [
        Exception_(
            kind=f"declaration_{row.state.value}",
            reference=row.declaration.number,
            detail=f"in {row.state.value} since {row.since.isoformat()}",
            trader=_code(repos, row.declaration.trader_id),
        )
        for row in stale_declarations(repos, now)
    ]


def _expired_bonds(repos: Repos, now: datetime) -> list[Exception_]:
    items: list[Exception_] = []
    for bond in repos.billing.bonds(limit=None):
        if bond.expired_at(now):
            items.append(
                Exception_(
                    kind="bond_expired",
                    reference=bond.reference,
                    detail=f"valid until {day_of(bond.valid_until, repos.session.timezone).isoformat()}",
                    amount=bond.used.format(symbol="$"),
                    trader=_code(repos, bond.trader_id),
                )
            )
    return items


def _overdue_transits(repos: Repos, now: datetime) -> list[Exception_]:
    return [
        Exception_(
            kind="transit_overdue",
            reference=movement.id,
            detail=f"deadline {day_of(movement.deadline_at, repos.session.timezone).isoformat()}",
            trader=_code(repos, repos.declarations.get(movement.declaration_id).trader_id),
        )
        for movement in repos.billing.open_transits()
        if movement.state is TransitState.OPEN and movement.is_overdue(now)
    ]


def _closing_drawbacks(repos: Repos, now: datetime) -> list[Exception_]:
    horizon = now + timedelta(days=DRAWBACK_WARNING_DAYS)
    return [
        Exception_(
            kind="drawback_closing",
            reference=claim.id,
            detail=f"window closes {day_of(claim.window_end, repos.session.timezone).isoformat()}",
            amount=claim.claim_amount.format(symbol="$"),
            trader=_code(repos, claim.trader_id),
        )
        for claim in repos.drawback.all(DrawbackState.DRAFT, limit=None)
        if now <= claim.window_end <= horizon
    ]
