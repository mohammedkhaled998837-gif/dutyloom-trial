"""One signed account history for the trader statement, the ledger and the trial balance.

A receipt reduces the debt on its bank date. Reversals and both kinds of payout
increase it on their own dates. A recovery reinstates debt as the new receipt pays it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from dutyloom.clock import format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.assessments import Assessment
from dutyloom.spec.enums import AssessmentState, DeclarationState
from dutyloom.spec.traders import Trader
from dutyloom.store.sql import require_window

__all__ = ["StatementLine", "TraderStatement", "TraderStatementService"]


@dataclass(frozen=True)
class StatementLine:
    """One movement on the statement: a charge raised or a payment received."""

    at: datetime
    kind: str
    reference: str
    description: str
    amount: Money
    debit: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "at": format_instant(self.at),
            "kind": self.kind,
            "reference": self.reference,
            "description": self.description,
            "amount": self.amount.format(symbol="$"),
            "debit": self.debit,
        }


@dataclass(frozen=True)
class TraderStatement:
    """A period of a trader's account, with the opening worked out and the closing read."""

    trader: Trader
    start: datetime
    end: datetime
    opening: Money
    charges: Money
    payments: Money
    refunded: Money
    closing: Money
    lines: tuple[StatementLine, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader.code,
            "from": format_instant(self.start),
            "to": format_instant(self.end),
            "opening": self.opening.format(symbol="$"),
            "charges": self.charges.format(symbol="$"),
            "payments": self.payments.format(symbol="$"),
            "refunded": self.refunded.format(symbol="$"),
            "closing": self.closing.format(symbol="$"),
            "movements": len(self.lines),
            "rows": [line.to_dict() for line in self.lines],
        }


def in_reading_order(lines: Sequence[StatementLine]) -> list[StatementLine]:
    """The movements oldest first, and a charge before the money that settles it.

    A charge and a receipt can carry the same instant - a file lodged on the morning the bank
    transfer landed - and the charge comes first: the money settles something that already
    existed, and a reader who meets the receipt first believes the trader paid before they were
    billed. The balance was right either way; the story was not.
    """
    return sorted(
        lines,
        key=lambda line: (line.at, 0 if line.kind == "charge" else 1, line.reference),
    )


def charge_changes(
    repos: Repos, trader_id: str, until: datetime
) -> list[tuple[datetime, str, str, Assessment | None, Assessment | None]]:
    """Charge once. Subsequent versions change that charge on their own dates.

    A statement opening must match the previous closing even when this period
    contains a replacement or void. Selecting only today's version erases it.
    """
    entries: list[tuple[datetime, str, str, Assessment | None, Assessment | None]] = []
    versions = repos.assessments.versions_for_trader(trader_id)
    replaced = {a.superseded_by: a for a in versions if a.superseded_by}
    for assessment in versions:
        if assessment.created_at >= until or assessment.state is AssessmentState.DRAFT:
            continue
        declaration = repos.declarations.get(assessment.declaration_id)
        reference = f"{declaration.number} v{assessment.version}"
        previous = replaced.get(assessment.id)
        kind = "charge" if previous is None else "amendment"
        entries.append((assessment.created_at, kind, reference, previous, assessment))
        if declaration.updated_at < until and (
            assessment.state is AssessmentState.VOID
            or (declaration.state is DeclarationState.VOID and assessment.state is AssessmentState.FINAL)
        ):
            entries.append((declaration.updated_at, "void", reference, assessment, None))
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
    """An eventual recovery or restoration leaves the original write-off in its month."""
    rows = repos.write_offs.for_trader(trader_id, include_restored=True)
    entries: list[tuple[datetime, str, str, Money]] = []
    for row in rows:
        original = row.amount
        for at, amount in repos.write_offs.trims(row.id):
            original += amount
            entries.append((at, "restore", "charge corrected", amount))
        entries.append((row.written_at, "write_off", row.reason, -original))
    recovered = {row.id: row for row in rows if row.recovered.cents}
    for row in rows:
        if row.restored_at is not None:
            entries.append((row.restored_at, "restore", row.restore_reason or row.reason, row.unrecovered))
    if recovered:
        for event in repos.audit.recoveries():
            if event.entity_id in recovered:
                entries.append(
                    (event.at, "recovery", event.entity_id, Money(int(event.payload["amount_cents"])))
                )
    return entries


def account_entries(
    repos: Repos, trader_id: str, *, until: datetime | None = None
) -> list[tuple[datetime, str, str, Money]]:
    """Debits raise the balance. Both kinds of payout consume held receipts."""
    cutoff = until or datetime.max.replace(tzinfo=timezone.utc)
    entries = [
        (at, kind, ref, (new.total if new else Money.zero()) - (old.total if old else Money.zero()))
        for at, kind, ref, old, new in charge_changes(repos, trader_id, cutoff)
    ]
    entries += _receipts(repos, trader_id)
    entries += _abandoned(repos, trader_id) + repos.billing.returns_for(trader_id)
    return sorted((entry for entry in entries if entry[0] < cutoff), key=lambda entry: entry[0])


class TraderStatementService:
    """Builds one trader's statement for a period from the records that own the numbers."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def opening_before(self, trader_id: str, instant: datetime) -> Money:
        return Money(
            sum(
                amount.cents
                for at, _, _, amount in account_entries(self.repos, trader_id, until=instant)
                if at < instant
            )
        )

    def statement(self, trader_id: str, *, start: datetime, end: datetime) -> TraderStatement:
        """Use the same signed movements as the running statement."""
        require_window(start, end)
        trader = self.repos.traders.get(trader_id)
        entries = account_entries(self.repos, trader_id, until=end)
        opening = Money(sum(amount.cents for at, _, _, amount in entries if at < start))
        lines: list[StatementLine] = []
        for at, kind, ref, amount in entries:
            reference = ref
            if not start <= at < end:
                continue
            description = kind.replace("_", " ")
            if kind == "charge":
                reference, _, version = reference.rpartition(" v")
                description = f"duty and tax assessed, version {version}"
            lines.append(
                StatementLine(
                    at=at,
                    kind="payment" if kind == "receipt" else kind,
                    reference=reference,
                    description=description,
                    amount=abs(amount),
                    debit=amount.cents >= 0,
                )
            )

        def total(*kinds: str) -> Money:
            return Money(sum(line.amount.cents for line in lines if line.kind in kinds))

        movement = sum(line.amount.cents if line.debit else -line.amount.cents for line in lines)
        return TraderStatement(
            trader=trader,
            start=start,
            end=end,
            opening=opening,
            charges=Money(
                sum(
                    line.amount.cents if line.debit else -line.amount.cents
                    for line in lines
                    if line.kind in {"charge", "amendment", "void"}
                )
            ),
            payments=total("payment"),
            refunded=total("refund", "credit_refund"),
            closing=Money(opening.cents + movement),
            lines=tuple(in_reading_order(lines)),
        )
