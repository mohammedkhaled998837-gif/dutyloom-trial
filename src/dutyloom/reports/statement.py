"""A trader's statement of account.

Charges and receipts in date order with a running balance, which is the document
a broker sends when a client asks what they owe. Charges come from final
assessments, receipts from payments, and the closing balance is the same number
the aging report carries - both read the same rows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.domain.trader_statement import account_entries
from dutyloom.money import Money
from dutyloom.reports.interest import lines_before
from dutyloom.spec.traders import Trader
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class StatementLine:
    """One charge or one receipt."""

    at: datetime
    kind: str
    reference: str
    amount: Money
    balance: Money

    def to_dict(self) -> dict[str, Any]:
        return {
            "at": self.at.isoformat(),
            "kind": self.kind,
            "reference": self.reference,
            "amount": self.amount.format(symbol="$"),
            "balance": self.balance.format(symbol="$"),
        }


@dataclass(frozen=True)
class Statement:
    """Everything that moved on one account, and where it ended up."""

    trader: Trader
    lines: tuple[StatementLine, ...]
    opening_balance: Money
    closing_balance: Money
    since: datetime | None = None
    until: datetime | None = None
    interest: Money = field(default_factory=Money.zero)
    waived: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader.code,
            "since": self.since.isoformat() if self.since else "",
            "until": self.until.isoformat() if self.until else "",
            "opening_balance": self.opening_balance.format(symbol="$"),
            "closing_balance": self.closing_balance.format(symbol="$"),
            "interest": self.interest.format(symbol="$"),
            "waived": self.waived,
            "rows": [line.to_dict() for line in self.lines],
        }


@dataclass(frozen=True)
class StatementBatch:
    """Every trader with something on the books, each with their own statement."""

    statements: tuple[Statement, ...]
    as_of: datetime

    @property
    def closing_total(self) -> Money:
        return Money(sum(statement.closing_balance.cents for statement in self.statements))

    @property
    def interest_total(self) -> Money:
        return Money(sum(statement.interest.cents for statement in self.statements))

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "traders": len(self.statements),
            "closing_total": self.closing_total.format(symbol="$"),
            "interest_total": self.interest_total.format(symbol="$"),
            "rows": [
                {
                    "trader": statement.trader.code,
                    "name": statement.trader.name,
                    "closing_balance": statement.closing_balance.format(symbol="$"),
                    "interest": statement.interest.format(symbol="$"),
                    "waived": statement.waived,
                    "lines": len(statement.lines),
                }
                for statement in self.statements
            ],
        }


def build_batch(
    repos: Repos, *, since: datetime | None = None, until: datetime | None = None
) -> StatementBatch:
    """One statement per trader with a balance, biggest closing balance first.

    A month-end run needs the whole book, not one account at a time, and it needs the totals
    to agree with the individual statements - so both come from the same call rather than
    from a second sum over the same rows.
    """
    statements: list[Statement] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        statement = build(repos, trader.id, since=since, until=until)
        if statement.closing_balance.cents == 0 and statement.interest.cents == 0:
            continue
        statements.append(statement)
    statements.sort(key=lambda statement: (-statement.closing_balance.cents, statement.trader.code))
    return StatementBatch(statements=tuple(statements), as_of=repos.session.clock.now())


def build(
    repos: Repos,
    trader_id: str,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> Statement:
    """Build the statement for one trader from charges and receipts.

    With a window, everything before it becomes the opening balance: a statement
    that started at zero mid-year would show a balance nobody could reconcile.
    """
    trader = repos.traders.get(trader_id)
    entries = account_entries(repos, trader_id, until=until)
    opening = Money.zero()
    if since is not None:
        opening = Money(sum(amount.cents for at, _, _, amount in entries if at < since))
        entries = [entry for entry in entries if entry[0] >= since]
    running = opening
    lines: list[StatementLine] = []
    for at, kind, reference, amount in entries:
        running = running + amount
        lines.append(StatementLine(at=at, kind=kind, reference=reference, amount=amount, balance=running))
    cutoff = min(until, repos.session.tomorrow()) if until else repos.session.tomorrow()
    last = day_of(cutoff - timedelta(microseconds=1), repos.session.timezone)
    interest = lines_before(repos, trader_id, cutoff, last.replace(day=1), last)
    return Statement(
        trader=trader,
        lines=tuple(lines),
        opening_balance=opening,
        closing_balance=running,
        since=since,
        until=until,
        interest=Money(sum(item.interest_to_date.cents for item in interest)),
        waived=sum(item.waived for item in interest),
    )
