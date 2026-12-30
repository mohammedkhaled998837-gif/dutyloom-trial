"""What each trader owes, what was given up on, and what the broker is holding.

Three reports already answer these separately: aging chases the outstanding duty, the
write-off report explains the abandonment, and the credit balance says what is sitting
on the account. A broker deciding whether to extend credit to a client needs the three
side by side, for one trader, on one line.

They are not netted into a single "exposure" figure. A credit is money the broker owes
back and an abandoned balance is money it decided not to collect; subtracting one from
the other produces a number that means nothing and hides both. `net_due` is the only
arithmetic here, and it is the outstanding duty less the credit held.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.ledger.balances import interest_for
from dutyloom.money import Money
from dutyloom.store.traders_repo import TraderFilter


@dataclass(frozen=True)
class ExposureLine:
    """One trader's position: owed, abandoned, held."""

    trader: str
    name: str
    outstanding: Money
    abandoned: Money
    credit: Money
    declarations: int
    interest: Money = field(default_factory=Money.zero)
    waived: int = 0

    @property
    def net_due(self) -> Money:
        """Outstanding duty less the credit held against it, negative when the credit is larger.

        Clamping at zero made an account that is a hundred in credit read as settled: the reader
        asking "who owes me" then could not tell a trader who owes nothing from a trader the
        broker owes. The sign carries that answer, the same way the statement's closing balance
        does.
        """
        return Money(self.outstanding.cents - self.credit.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "outstanding": self.outstanding.format(symbol="$"),
            "interest": self.interest.format(symbol="$"),
            "waived": self.waived,
            "abandoned": self.abandoned.format(symbol="$"),
            "credit": self.credit.format(symbol="$"),
            "net_due": self.net_due.format(symbol="$"),
            "declarations": self.declarations,
        }


@dataclass(frozen=True)
class ExposureReport:
    """Every trader's position, heaviest first."""

    lines: tuple[ExposureLine, ...]

    @property
    def total_outstanding(self) -> Money:
        return Money(sum(line.outstanding.cents for line in self.lines))

    @property
    def total_abandoned(self) -> Money:
        return Money(sum(line.abandoned.cents for line in self.lines))

    @property
    def total_interest(self) -> Money:
        """Interest run up across every trader, at the configured rate."""
        return Money(sum(line.interest.cents for line in self.lines))

    @property
    def total_credit(self) -> Money:
        return Money(sum(line.credit.cents for line in self.lines))

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_outstanding": self.total_outstanding.format(symbol="$"),
            "total_abandoned": self.total_abandoned.format(symbol="$"),
            "total_credit": self.total_credit.format(symbol="$"),
            "total_interest": self.total_interest.format(symbol="$"),
            "traders": len(self.lines),
        }


def _outstanding(repos: Repos, trader_id: str) -> tuple[Money, int, Money, int]:
    """What a trader still owes, on how many declarations, and the interest on it."""
    total = Money.zero()
    interest = Money.zero()
    waived = 0
    count = 0
    for assessment in repos.assessments.outstanding(trader_id):
        due = balance_for(repos, assessment).outstanding
        if due.cents > 0:
            total = Money(total.cents + due.cents)
            count += 1
            declaration = repos.declarations.get(assessment.declaration_id)
            due_on = day_of(declaration.lodged_at or declaration.created_at, repos.session.timezone)
            if repos.waivers.active_for(assessment.id) is not None:
                waived += 1
            interest = interest + interest_for(repos, assessment, due_on=due_on)
    return total, count, interest, waived


def _abandoned(repos: Repos, trader_id: str) -> Money:
    """What is still written off for a trader, after any recoveries."""
    total = sum(
        repos.write_offs.unrecovered_for(assessment.id)
        for assessment in repos.assessments.written_off(trader_id)
    )
    return Money(total)


def build(repos: Repos, *, trader_id: str | None = None, min_interest: Money | None = None) -> ExposureReport:
    """Build the position for one trader, or for every trader with a balance."""
    traders = [repos.traders.get(trader_id)] if trader_id else repos.traders.all(TraderFilter(limit=None))
    lines: list[ExposureLine] = []
    for trader in traders:
        outstanding, count, interest, waived = _outstanding(repos, trader.id)
        abandoned = _abandoned(repos, trader.id)
        credit = repos.billing.credit_balance(trader.id)
        if outstanding.cents == 0 and abandoned.cents == 0 and credit.cents == 0:
            continue
        if min_interest is not None and interest.cents < min_interest.cents:
            continue
        lines.append(
            ExposureLine(
                trader=trader.code,
                name=trader.name,
                outstanding=outstanding,
                abandoned=abandoned,
                credit=credit,
                declarations=count,
                interest=interest,
                waived=waived,
            )
        )
    lines.sort(key=lambda line: line.outstanding.cents, reverse=True)
    return ExposureReport(lines=tuple(lines))


__all__ = ["ExposureLine", "ExposureReport", "build"]
