"""A trader's statement of account.

Charges and receipts in date order with a running balance, which is the document
a broker sends when a client asks what they owe. Charges come from final
assessments, receipts from payments, and the closing balance is the same number
the aging report carries - both read the same rows.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from dutyloom.clock import day_of
from dutyloom.domain.context import Repos
from dutyloom.ledger.balances import balance_for, interest_for
from dutyloom.money import Money
from dutyloom.spec.enums import AssessmentState, DeclarationState, RefundState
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


def _charges(repos: Repos, trader_id: str) -> list[tuple[datetime, str, str, Money]]:
    """Every charge that was really due: no superseded version, no voided one."""
    entries: list[tuple[datetime, str, str, Money]] = []
    for assessment in repos.assessments.versions_for_trader(trader_id):
        declaration = repos.declarations.get(assessment.declaration_id)
        if assessment.state is not AssessmentState.FINAL:
            continue
        if declaration.state is DeclarationState.VOID:
            continue
        entries.append(
            (
                assessment.created_at,
                "charge",
                f"{declaration.number} v{assessment.version}",
                assessment.total,
            )
        )
    return entries


def _receipts(repos: Repos, trader_id: str) -> list[tuple[datetime, str, str, Money]]:
    """Money in, and the reversal of any payment that did not stay."""
    entries: list[tuple[datetime, str, str, Money]] = []
    for payment in repos.billing.payments(trader_id, limit=None):
        entries.append((payment.received_at, "receipt", payment.reference or payment.id, -payment.amount))
        if payment.reversed_at is not None:
            entries.append((payment.reversed_at, "reversal", payment.reference or payment.id, payment.amount))
    return entries


def _abandoned(repos: Repos, trader_id: str) -> list[tuple[datetime, str, str, Money]]:
    """What is still written off: a recovered debt came back as a receipt."""
    return [
        (written.written_at, "write_off", written.reason, -written.unrecovered)
        for written in repos.write_offs.for_trader(trader_id)
        if written.unrecovered.cents
    ]


def _refunds(repos: Repos, trader_id: str) -> list[tuple[datetime, str, str, Money]]:
    """Refunds that were actually paid, never ones still in flight."""
    return [
        (claim.paid_at, "refund", claim.reference or claim.id, -claim.amount)
        for claim in repos.refunds.for_trader(trader_id)
        if claim.state is RefundState.PAID and claim.paid_at is not None
    ]


def _credit_refunds(repos: Repos, trader_id: str) -> list[tuple[datetime, str, str, Money]]:
    """Money handed back that no charge ever covered: it never touched a receipt.

    It moves the balance towards zero, not away from it: the broker was holding a credit, and
    paying it out ends that debt. Recorded as a receipt it doubled the balance instead - a
    hundred returned to a trader holding a hundred read as two hundred owed to them.
    """
    return [
        (refund.paid_at, "credit_refund", refund.reference or refund.id, refund.amount)
        for refund in repos.credit_refunds.for_trader(trader_id)
    ]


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


def _interest_for_trader(repos: Repos, trader_id: str) -> Money:
    """Interest on everything this trader still owes, as a memo beside the balance.

    It is not a statement line: no money moved, and a statement that invented a movement
    would stop reconciling with the ledger. It sits beside the closing balance so the
    trader reading the letter sees what waiting has added.
    """
    total = Money.zero()
    for assessment in repos.assessments.outstanding(trader_id):
        if balance_for(repos, assessment).outstanding.cents == 0:
            continue
        declaration = repos.declarations.get(assessment.declaration_id)
        due_on = day_of(declaration.lodged_at or declaration.created_at, repos.session.timezone)
        total = total + interest_for(repos, assessment, due_on=due_on)
    return total


def _waived_count(repos: Repos, trader_id: str) -> int:
    """How many of this trader's balances have their interest waived."""
    count = 0
    for assessment in repos.assessments.outstanding(trader_id):
        if balance_for(repos, assessment).outstanding.cents == 0:
            continue
        if repos.waivers.active_for(assessment.id) is not None:
            count += 1
    return count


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
    entries = _charges(repos, trader_id) + _receipts(repos, trader_id)
    entries += _abandoned(repos, trader_id) + _refunds(repos, trader_id)
    entries += _credit_refunds(repos, trader_id)
    entries.sort(key=lambda entry: entry[0])
    opening = Money.zero()
    if since is not None:
        opening = Money(sum(amount.cents for at, _, _, amount in entries if at < since))
        entries = [entry for entry in entries if entry[0] >= since]
    if until is not None:
        entries = [entry for entry in entries if entry[0] <= until]
    running = opening
    lines: list[StatementLine] = []
    for at, kind, reference, amount in entries:
        running = running + amount
        lines.append(StatementLine(at=at, kind=kind, reference=reference, amount=amount, balance=running))
    return Statement(
        trader=trader,
        lines=tuple(lines),
        opening_balance=opening,
        closing_balance=running,
        since=since,
        until=until,
        interest=_interest_for_trader(repos, trader_id),
        waived=_waived_count(repos, trader_id),
    )
