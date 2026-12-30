"""Outstanding duty by age.

The buckets are the ones a broker chases money in: current, then 30, 60 and 90
days past lodgement. An assessment appears here only while it is final and not
fully allocated, so the report can never disagree with the payment ledger - both
read the same two tables.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from dutyloom.clock import day_of, elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.ledger.balances import interest_for, outstanding_cents
from dutyloom.money import Money

BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("0-30", 0, 30),
    ("31-60", 31, 60),
    ("61-90", 61, 90),
    ("90+", 91, None),
)


@dataclass(frozen=True)
class OutstandingRow:
    """One unpaid assessment."""

    declaration_number: str
    trader_code: str
    lodged_at: datetime
    age_days: int
    total: Money
    paid: Money
    refunded: Money
    written_off: Money
    recovered: Money
    interest: Money = field(default_factory=Money.zero)
    waived: bool = False
    disputed: bool = False
    voided: bool = False

    @property
    def balance(self) -> Money:
        settled = self.paid + self.refunded + self.written_off
        return outstanding_cents(self.total, settled, voided=self.voided)

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration_number,
            "trader": self.trader_code,
            "lodged_at": self.lodged_at.isoformat(),
            "age_days": self.age_days,
            "total": self.total.format(symbol="$"),
            "paid": self.paid.format(symbol="$"),
            "refunded": self.refunded.format(symbol="$"),
            "written_off": self.written_off.format(symbol="$"),
            "recovered": self.recovered.format(symbol="$"),
            "balance": self.balance.format(symbol="$"),
            "interest": self.interest.format(symbol="$"),
            "waived": self.waived,
            "disputed": self.disputed,
        }


@dataclass(frozen=True)
class Bucket:
    """One aging bucket and its total."""

    label: str
    count: int
    balance: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "bucket": self.label,
            "count": self.count,
            "balance": self.balance.format(symbol="$"),
        }


@dataclass(frozen=True)
class AgingReport:
    """The buckets plus the individual rows behind them."""

    rows: tuple[OutstandingRow, ...]
    buckets: tuple[Bucket, ...]

    @property
    def waived(self) -> int:
        """Balances whose interest the broker has decided not to charge."""
        return sum(1 for row in self.rows if row.waived)

    @property
    def disputed(self) -> int:
        """Balances whose charge is under argument, so no interest runs on them."""
        return sum(1 for row in self.rows if row.disputed)

    @property
    def total_interest(self) -> Money:
        """Interest run up on every unpaid balance, at the configured rate."""
        return Money(sum(row.interest.cents for row in self.rows))

    @property
    def total_outstanding(self) -> Money:
        running = Money.zero()
        for row in self.rows:
            running = running + row.balance
        return running

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_outstanding": self.total_outstanding.format(symbol="$"),
            "total_interest": self.total_interest.format(symbol="$"),
            "waived": self.waived,
            "disputed": self.disputed,
            "buckets": [bucket.to_dict() for bucket in self.buckets],
            "rows": [row.to_dict() for row in self.rows],
        }


def bucket_for(age_days: int) -> str:
    """The bucket label an age falls into."""
    for label, low, high in BUCKETS:
        if age_days >= low and (high is None or age_days <= high):
            return label
    return BUCKETS[-1][0]


def build(
    repos: Repos,
    *,
    trader_id: str | None = None,
    include_abandoned: bool = False,
    waived_only: bool = False,
    disputed_only: bool = False,
    min_days: int = 0,
) -> AgingReport:
    """The buckets, plus the rows behind them.

    A declaration that was written off in full owes nothing, so it leaves the report:
    chasing a debt somebody decided to abandon is exactly what a write-off exists to
    stop. ``include_abandoned`` puts those rows back, with nothing in the balance, for
    the operator who wants to see the whole history in one place. ``waived_only`` and
    ``disputed_only`` narrow the rows to the ones a decision has already touched, which is
    how somebody checks that the decisions were the ones they meant. ``min_days`` keeps only the
    balances that have been late at least that long, and it narrows the whole report - rows,
    buckets and totals alike - because the question it answers is "what is left on the old debt",
    and a total that still counted the young balances would answer a different one.
    """
    now = repos.session.clock.now()
    assessments = repos.assessments.outstanding(trader_id)
    if include_abandoned:
        seen = {assessment.id for assessment in assessments}
        assessments += [
            assessment for assessment in repos.assessments.written_off(trader_id) if assessment.id not in seen
        ]
    rows: list[OutstandingRow] = []
    for assessment in assessments:
        declaration = repos.declarations.get(assessment.declaration_id)
        trader = repos.traders.get(declaration.trader_id)
        lodged = declaration.lodged_at or declaration.created_at
        balance = balance_for(repos, assessment)
        if balance.outstanding.cents == 0 and not include_abandoned:
            continue
        age_days = elapsed_days(lodged, now, repos.session.timezone)
        if age_days < max(0, min_days):
            continue
        rows.append(
            OutstandingRow(
                declaration_number=declaration.number,
                trader_code=trader.code,
                lodged_at=lodged,
                age_days=age_days,
                total=assessment.total,
                paid=balance.paid,
                voided=balance.voided,
                refunded=balance.refunded,
                written_off=balance.written_off,
                recovered=Money(repos.write_offs.recovered_for(assessment.id)),
                interest=interest_for(
                    repos,
                    assessment,
                    due_on=day_of(lodged, repos.session.timezone),
                    as_of=day_of(now, repos.session.timezone),
                ),
                waived=repos.waivers.active_for(assessment.id) is not None,
                disputed=repos.disputes.open_for(assessment.id) is not None,
            )
        )
    if waived_only:
        rows = [row for row in rows if row.waived]
    if disputed_only:
        rows = [row for row in rows if row.disputed]
    rows.sort(key=lambda row: row.age_days, reverse=True)
    buckets = []
    for label, _, _ in BUCKETS:
        members = [row for row in rows if bucket_for(row.age_days) == label]
        running = Money.zero()
        for row in members:
            running = running + row.balance
        buckets.append(Bucket(label=label, count=len(members), balance=running))
    return AgingReport(rows=tuple(rows), buckets=tuple(buckets))
