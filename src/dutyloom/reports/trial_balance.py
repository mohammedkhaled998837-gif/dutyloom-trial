"""One page that says what moved and where the ledger stands.

The statement answers this for one trader; aging answers it for the money still owed.
Neither answers it for the business, which is the question an accountant asks at the end
of a period: how much was charged, how much came in, how much went back out, how much
was abandoned, and what is left on the books at the end.

The closing position is not computed by adding the movements up and hoping. It is read
from the same rules every other report reads - outstanding duty less the credit held -
and a test holds the two against each other, which is what makes this page a
reconciliation rather than another total.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.reports.month_close import MonthWindow
from dutyloom.spec.enums import AssessmentState, DeclarationState, RefundState
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class Movement:
    """One kind of movement: how many, and how much."""

    kind: str
    count: int
    total: Money

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "count": self.count, "total": self.total.format(symbol="$")}


@dataclass(frozen=True)
class TrialBalance:
    """Every movement in a period, and the position at the end of it."""

    since: datetime | None
    until: datetime | None
    movements: tuple[Movement, ...]
    outstanding: Money
    credit: Money
    written_off: Money

    @property
    def closing(self) -> Money:
        """What is still owed at the end, less the money the broker is holding.

        Negative when the broker holds more than is owed, because that is the answer: clamping at
        zero made an account a hundred in credit read as settled, and it disagreed with the
        statement and the trader's own balance beside it (defect 13).
        """
        return Money(self.outstanding.cents - self.credit.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": self.since.isoformat() if self.since else None,
            "until": self.until.isoformat() if self.until else None,
            "movements": [movement.to_dict() for movement in self.movements],
            "outstanding": self.outstanding.format(symbol="$"),
            "credit": self.credit.format(symbol="$"),
            "written_off": self.written_off.format(symbol="$"),
            "closing": self.closing.format(symbol="$"),
        }


def _in_window(moment: datetime, since: datetime | None, until: datetime | None) -> bool:
    if since is not None and moment < since:
        return False
    return not (until is not None and moment > until)


def _movement(kind: str, amounts: list[Money]) -> Movement:
    total = Money.zero()
    for amount in amounts:
        total = Money(total.cents + amount.cents)
    return Movement(kind=kind, count=len(amounts), total=total)


def _charges(repos: Repos, since: datetime | None, until: datetime | None) -> list[Money]:
    amounts: list[Money] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for assessment in repos.assessments.versions_for_trader(trader.id):
            declaration = repos.declarations.get(assessment.declaration_id)
            if assessment.state is not AssessmentState.FINAL:
                continue
            if declaration.state is DeclarationState.VOID:
                continue
            if _in_window(assessment.created_at, since, until):
                amounts.append(assessment.total)
    return amounts


def _receipts(repos: Repos, since: datetime | None, until: datetime | None) -> list[Money]:
    amounts: list[Money] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for payment in repos.billing.payments(trader.id, limit=None):
            if payment.is_reversed:
                continue
            if _in_window(payment.received_at, since, until):
                amounts.append(payment.amount)
    return amounts


def _reversals(repos: Repos, since: datetime | None, until: datetime | None) -> list[Money]:
    amounts: list[Money] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for payment in repos.billing.payments(trader.id, limit=None):
            if payment.reversed_at is not None and _in_window(payment.reversed_at, since, until):
                amounts.append(payment.amount)
    return amounts


def _refunds(repos: Repos, since: datetime | None, until: datetime | None) -> list[Money]:
    amounts: list[Money] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for claim in repos.refunds.for_trader(trader.id):
            paid_at = claim.paid_at
            if claim.state is RefundState.PAID and paid_at is not None and _in_window(paid_at, since, until):
                amounts.append(claim.amount)
    return amounts


def _abandoned(repos: Repos, since: datetime | None, until: datetime | None) -> list[Money]:
    amounts: list[Money] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for written in repos.write_offs.for_trader(trader.id):
            if _in_window(written.written_at, since, until):
                amounts.append(written.unrecovered)
    return amounts


def _credit_refunds(repos: Repos, since: datetime | None, until: datetime | None) -> list[Money]:
    amounts: list[Money] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for refund in repos.credit_refunds.for_trader(trader.id):
            if _in_window(refund.paid_at, since, until):
                amounts.append(refund.amount)
    return amounts


def build(repos: Repos, *, since: datetime | None = None, until: datetime | None = None) -> TrialBalance:
    """Every movement in the window, and the position at the end of it."""
    outstanding = Money.zero()
    written_off = Money.zero()
    credit = Money.zero()
    for trader in repos.traders.all(TraderFilter(limit=None)):
        for assessment in repos.assessments.outstanding(trader.id):
            due = balance_for(repos, assessment).outstanding
            outstanding = Money(outstanding.cents + due.cents)
        for assessment in repos.assessments.written_off(trader.id):
            written_off = Money(written_off.cents + repos.write_offs.unrecovered_for(assessment.id))
        credit = Money(credit.cents + repos.billing.credit_balance(trader.id).cents)

    return TrialBalance(
        since=since,
        until=until,
        movements=(
            _movement("charges", _charges(repos, since, until)),
            _movement("receipts", _receipts(repos, since, until)),
            _movement("reversals", _reversals(repos, since, until)),
            _movement("refunds", _refunds(repos, since, until)),
            _movement("write_offs", _abandoned(repos, since, until)),
            _movement("credit_refunds", _credit_refunds(repos, since, until)),
        ),
        outstanding=outstanding,
        credit=credit,
        written_off=written_off,
    )


def window_of(window: MonthWindow) -> tuple[datetime, datetime]:
    """The bounds of a month, for a caller that has a month in mind."""
    return window.starts_at, window.ends_at


__all__ = ["Movement", "TrialBalance", "build", "window_of"]
