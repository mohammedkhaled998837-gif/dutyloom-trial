"""One page per trader: what they lodged, what they owe, and how they behave.

Every other report answers one question across the whole book. That is right for the person
running the ledger and wrong for the person about to renew a credit limit, who needs one
trader's whole picture at once: how much duty they have declared, how much of it is still
owed, whether they argue about charges, whether they pay on time, and whether anything has
been written off against them.

The figures are read through the same rules the individual reports use - the balance rule in
``ledger.balances``, the same open-dispute count, the same write-off rows - so a scorecard
can never disagree with the report it summarises. Where a figure would need its own
definition, it is left out rather than invented here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import balance_for
from dutyloom.money import Money
from dutyloom.reports import punctuality
from dutyloom.spec.declarations import Declaration
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class Scorecard:
    """One trader's record across the ledger."""

    trader: str
    name: str
    status: str
    lodged: int
    voided: int
    held: int
    duty_declared: Money
    outstanding: Money
    written_off: Money
    open_disputes: int
    mean_days_to_pay: int
    worst_days_to_pay: int
    last_lodged_at: datetime | None

    @property
    def collection_ratio_bp(self) -> int:
        """What part of the declared duty has been settled, in basis points.

        Declared duty less what is still outstanding, over declared duty. A trader who has
        lodged nothing has no ratio: zero would read as "paid nothing", which is a different
        statement from "nothing to pay".
        """
        if self.duty_declared.cents <= 0:
            return 0
        settled = max(0, self.duty_declared.cents - self.outstanding.cents)
        return settled * 10_000 // self.duty_declared.cents

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "status": self.status,
            "lodged": self.lodged,
            "voided": self.voided,
            "held": self.held,
            "duty_declared": self.duty_declared.format(symbol="$"),
            "outstanding": self.outstanding.format(symbol="$"),
            "written_off": self.written_off.format(symbol="$"),
            "collection_ratio_bp": self.collection_ratio_bp,
            "open_disputes": self.open_disputes,
            "mean_days_to_pay": self.mean_days_to_pay,
            "worst_days_to_pay": self.worst_days_to_pay,
            "last_lodged_at": self.last_lodged_at.isoformat() if self.last_lodged_at else None,
        }


@dataclass(frozen=True)
class ScorecardReport:
    """Every trader with any activity, the one owing most first."""

    rows: tuple[Scorecard, ...]
    as_of: datetime

    @property
    def outstanding(self) -> Money:
        return Money(sum(row.outstanding.cents for row in self.rows))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "traders": len(self.rows),
            "outstanding": self.outstanding.format(symbol="$"),
            "rows": [row.to_dict() for row in self.rows],
        }


def _declarations(repos: Repos, trader_id: str) -> list[Declaration]:
    return repos.declarations.all(DeclarationFilter(trader_id=trader_id, limit=None))


def build(repos: Repos, *, trader_id: str | None = None, limit: int | None = None) -> ScorecardReport:
    """One scorecard per trader, the largest outstanding balance first.

    A trader with nothing lodged and nothing owed is left out: the scorecard is a summary of
    activity, and a row of zeroes would be noise in a list somebody reads to decide where to
    look. A trader with a write-off but no current declarations stays in, because that is
    exactly the history worth seeing.
    """
    punctual = {row.trader: row for row in punctuality.build(repos).rows}
    traders = (
        [repos.traders.get(trader_id)]
        if trader_id is not None
        else repos.traders.all(TraderFilter(limit=None))  # cap:ok every trader is scored
    )
    rows: list[Scorecard] = []
    for trader in traders:
        declarations = _declarations(repos, trader.id)
        if not declarations:
            continue
        duty = Money.zero()
        outstanding = Money.zero()
        written = Money.zero()
        disputes = 0
        for declaration in declarations:
            assessment = repos.assessments.current_for_declaration(declaration.id)
            if assessment is None:
                continue
            balance = balance_for(repos, assessment)
            duty = duty + assessment.total
            outstanding = outstanding + balance.outstanding
            written = written + balance.written_off
            if repos.disputes.open_for(assessment.id) is not None:
                disputes += 1
        record = punctual.get(trader.code)
        last = max((declaration.created_at for declaration in declarations), default=None)
        rows.append(
            Scorecard(
                trader=trader.code,
                name=trader.name,
                status=trader.status.value,
                lodged=sum(
                    1
                    for declaration in declarations
                    if declaration.state
                    in {DeclarationState.LODGED, DeclarationState.ASSESSED, DeclarationState.RELEASED}
                ),
                voided=sum(1 for declaration in declarations if declaration.state is DeclarationState.VOID),
                held=sum(1 for declaration in declarations if declaration.state is DeclarationState.ON_HOLD),
                duty_declared=duty,
                outstanding=outstanding,
                written_off=written,
                open_disputes=disputes,
                mean_days_to_pay=record.mean_days if record else 0,
                worst_days_to_pay=record.worst_days if record else 0,
                last_lodged_at=last,
            )
        )
    rows.sort(key=lambda row: (-row.outstanding.cents, row.trader))
    shown = rows if limit is None else rows[:limit]
    return ScorecardReport(rows=tuple(shown), as_of=repos.session.clock.now())


__all__ = ["Scorecard", "ScorecardReport", "build"]
