"""A dunning letter, written out of the ledger rather than remembered.

Chasing money is where a broker's records and its words stop agreeing: the statement says
one figure, the letter says another, and the difference is a phone call that starts badly.
This builds the text from the same reports everything else reads - the statement balance, the
interest the waiting has cost, and the declarations behind both - so the letter cannot
disagree with the ledger, and a person can read it before it goes anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger import balance_for
from dutyloom.ledger.balances import oldest_unpaid
from dutyloom.money import Money
from dutyloom.reports.statement import build as build_statement
from dutyloom.store.traders_repo import TraderFilter

MAX_LINES = 10

OVERDUE = "overdue"
INTEREST = "interest"
DISPUTED = "disputed"


@dataclass(frozen=True)
class LetterLine:
    """One unpaid declaration as the letter states it."""

    declaration: str
    lodged_on: date
    outstanding: Money
    days_late: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "declaration": self.declaration,
            "lodged_on": self.lodged_on.isoformat(),
            "outstanding": self.outstanding.format(symbol="$"),
            "days_late": self.days_late,
        }


@dataclass(frozen=True)
class Letter:
    """The text, plus the figures it was built from."""

    trader: str
    name: str
    email: str | None
    balance: Money
    interest: Money
    total: Money
    lines: tuple[LetterLine, ...]
    text: str
    as_of: date
    disputed: tuple[LetterLine, ...] = ()

    @property
    def reason(self) -> str:
        """Why this letter exists, in one word, for grouping a pile of them.

        The order matters: a letter that names a disputed item is about the argument first,
        even when interest has also run up somewhere else on the account - that is the call
        the trader is going to make.
        """
        if self.disputed:
            return DISPUTED
        if self.interest.cents > 0:
            return INTEREST
        return OVERDUE

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "name": self.name,
            "email": self.email,
            "balance": self.balance.format(symbol="$"),
            "interest": self.interest.format(symbol="$"),
            "total": self.total.format(symbol="$"),
            "as_of": self.as_of.isoformat(),
            "lines": [line.to_dict() for line in self.lines],
            "disputed": [line.to_dict() for line in self.disputed],
            "letter": self.text,
            "reason": self.reason,
        }


def build(repos: Repos, trader_id: str, *, greeting: str | None = None) -> Letter:
    """Build the letter for one trader, or refuse when there is nothing to chase.

    The interest line appears only when a rate is configured and something has actually run
    up, because a letter that demands a charge the ledger reports as zero is the fastest way
    to lose an argument the broker was going to win.
    """
    trader = repos.traders.get(trader_id)
    statement = build_statement(repos, trader_id)
    today = repos.today()
    rows: list[LetterLine] = []
    for assessment in repos.assessments.outstanding(trader_id):
        outstanding = balance_for(repos, assessment).outstanding
        if outstanding.cents == 0:
            continue
        declaration = repos.declarations.get(assessment.declaration_id)
        lodged = day_of(oldest_unpaid(repos, assessment, outstanding), repos.session.timezone)
        rows.append(
            LetterLine(
                declaration=declaration.number,
                lodged_on=lodged,
                outstanding=outstanding,
                days_late=max(0, (today - lodged).days),
            )
        )
    rows.sort(key=lambda row: (-row.days_late, row.declaration))
    disputed = tuple(
        row for row in rows if repos.disputes.open_for(_assessment_id(repos, row.declaration)) is not None
    )
    balance = statement.closing_balance
    interest = statement.interest
    total = Money(balance.cents + interest.cents)
    text = _render(
        trader_name=trader.name,
        trader_code=trader.code,
        greeting=greeting or "Dear Sir or Madam,",
        balance=balance,
        interest=interest,
        total=total,
        rows=tuple(rows[:MAX_LINES]),
        disputed=disputed,
        as_of=today,
    )
    return Letter(
        trader=trader.code,
        name=trader.name,
        email=trader.email,
        balance=balance,
        interest=interest,
        total=total,
        lines=tuple(rows[:MAX_LINES]),
        text=text,
        as_of=today,
        disputed=disputed,
    )


def group_by_reason(letters: list[Letter]) -> dict[str, list[Letter]]:
    """Split a batch by why each letter is being written, biggest group first."""
    groups: dict[str, list[Letter]] = {}
    for letter in letters:
        groups.setdefault(letter.reason, []).append(letter)
    return dict(sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])))


def build_all(repos: Repos, *, min_balance: Money | None = None, limit: int = 50) -> list[Letter]:
    """One letter per trader who owes at least ``min_balance``, biggest balance first.

    A batch is not a mailing: it is the same text a person reads before anything leaves the
    building, ordered so the largest debts are at the top of the pile.
    """
    floor = min_balance or Money(1)
    letters: list[Letter] = []
    for trader in repos.traders.all(TraderFilter(limit=None)):
        letter = build(repos, trader.id)
        if letter.balance.cents < floor.cents:
            continue
        letters.append(letter)
    letters.sort(key=lambda item: (-item.total.cents, item.trader))
    return letters[: max(1, limit)]


def _assessment_id(repos: Repos, number: str) -> str:
    """The current assessment id behind a declaration number, for the dispute lookup."""
    declaration = repos.declarations.find_by_number(number)
    if declaration is None:
        return ""
    assessment = repos.assessments.current_for_declaration(declaration.id)
    return assessment.id if assessment is not None else ""


def _render(
    *,
    trader_name: str,
    trader_code: str,
    greeting: str,
    balance: Money,
    interest: Money,
    total: Money,
    rows: tuple[LetterLine, ...],
    disputed: tuple[LetterLine, ...],
    as_of: date,
) -> str:
    """The letter itself: plain text, no markup, readable in any mail client."""
    parts = [
        f"{as_of.isoformat()}",
        "",
        f"Account: {trader_name} ({trader_code})",
        "",
        greeting,
        "",
        f"Our records show {balance.format(symbol='$')} of duty outstanding on your account"
        f" as at {as_of.isoformat()}.",
    ]
    if rows:
        parts.append("")
        parts.append("The open items are:")
        for row in rows:
            parts.append(
                f"  {row.declaration}  lodged {row.lodged_on.isoformat()}  "
                f"{row.outstanding.format(symbol='$')}  ({row.days_late} days)"
            )
    if disputed:
        parts.append("")
        parts.append("The following items are under discussion with us and are not accruing interest:")
        for row in disputed:
            parts.append(f"  {row.declaration}  {row.outstanding.format(symbol='$')}")
    if interest.cents > 0:
        parts.append("")
        parts.append(
            f"Interest on the late balance is {interest.format(symbol='$')}, which brings the"
            f" amount now due to {total.format(symbol='$')}."
        )
    parts.extend(
        [
            "",
            "If payment has already been made, please send the reference and we will reconcile it.",
            "",
            "Yours faithfully,",
            "Duty ledger",
        ]
    )
    return "\n".join(parts) + "\n"
