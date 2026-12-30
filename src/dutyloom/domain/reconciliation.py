"""Matching a bank statement against the payments the ledger recorded.

A broker pays duty from a bank account, and the bank's view of the month is the
only independent record that the money left. Reconciliation pairs the two sides
so a missing entry, a transposed amount or a payment recorded against the wrong
trader shows up before month end rather than at an audit.

The matching rules are deliberately boring and ordered, because a broker has to
be able to explain every line to an auditor:

1. same normalised reference and signed amount - matched, or returned for reversed payments;
2. same amount, exactly one candidate in the window - probable;
3. same reference, different amount - amount mismatch, worth a human look;
4. same amount, several candidates - ambiguous, never guessed;
5. nothing - unmatched statement line, or a recorded payment the bank never saw.

Nothing here decides anything: it reports, and the broker resolves the residue.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from enum import Enum
from typing import Final

from dutyloom.clock import day_of, day_window
from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.billing import Payment

DEFAULT_TOLERANCE_DAYS: Final = 3
MAX_WINDOW_PAYMENTS: Final = 5000
_NON_ALNUM = re.compile(r"[^0-9A-Z]")


class MatchKind(str, Enum):
    """How one statement line relates to the ledger."""

    RETURNED = "returned"
    MATCHED = "matched"
    PROBABLE = "probable"
    AMOUNT_MISMATCH = "amount_mismatch"
    AMBIGUOUS = "ambiguous"
    UNMATCHED_STATEMENT = "unmatched_statement"
    UNRECORDED_PAYMENT = "unrecorded_payment"

    @property
    def is_exception(self) -> bool:
        """True when a person has to look at this line."""
        return self not in {MatchKind.MATCHED, MatchKind.PROBABLE, MatchKind.RETURNED}


@dataclass(frozen=True)
class StatementLine:
    """One row of a bank statement, as the broker's bank printed it."""

    number: int
    value_date: date
    amount: Money
    reference: str | None = None
    description: str | None = None

    @property
    def normalised_reference(self) -> str:
        return normalise_reference(self.reference)

    def to_dict(self) -> dict[str, object]:
        return {
            "row": self.number,
            "value_date": self.value_date.isoformat(),
            "amount": self.amount.format(),
            "reference": self.reference or "",
        }


@dataclass(frozen=True)
class Match:
    """One pairing, or one line that could not be paired."""

    kind: MatchKind
    statement: StatementLine | None = None
    payment: Payment | None = None
    note: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind.value,
            "exception": self.kind.is_exception,
            "statement": self.statement.to_dict() if self.statement else None,
            "payment_id": self.payment.id if self.payment else None,
            "payment_reference": (self.payment.reference or "") if self.payment else "",
            "payment_amount": self.payment.amount.format() if self.payment else "",
            "note": self.note,
        }


@dataclass
class ReconciliationResult:
    """The whole comparison, ready to render or export."""

    matches: list[Match] = field(default_factory=list)
    tolerance_days: int = DEFAULT_TOLERANCE_DAYS

    @property
    def exceptions(self) -> list[Match]:
        return [match for match in self.matches if match.kind.is_exception]

    @property
    def balanced(self) -> bool:
        """True when every line on both sides found its partner."""
        return not self.exceptions

    def counts(self) -> dict[str, int]:
        counts = {kind.value: 0 for kind in MatchKind}
        for match in self.matches:
            counts[match.kind.value] += 1
        return counts

    def to_dict(self) -> dict[str, object]:
        return {
            "rows": [match.to_dict() for match in self.matches],
            "counts": self.counts(),
            "exceptions": len(self.exceptions),
            "balanced": self.balanced,
            "tolerance_days": self.tolerance_days,
            "statement_total": _total(
                match.statement.amount for match in self.matches if match.statement is not None
            ).format(),
            "matched_total": _total(
                match.payment.amount
                for match in self.matches
                if match.payment is not None and not match.kind.is_exception
            ).format(),
        }


def normalise_reference(text: str | None) -> str:
    """Fold a reference to the characters that actually distinguish it.

    Banks print the same reference as ``DUTY/DECL-1``, ``duty decl 1`` and
    ``DUTYDECL1``. Comparing the folded form is the only comparison that does
    not depend on the bank's punctuation.
    """
    if not text:
        return ""
    return _NON_ALNUM.sub("", text.upper())


def _total(amounts: Iterable[Money]) -> Money:
    total = Money.zero()
    for amount in amounts:
        total = total + amount
    return total


class Reconciler:
    """Pairs statement lines with recorded payments for one trader."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def reconcile(
        self,
        lines: Sequence[StatementLine],
        *,
        trader_code: str,
        tolerance_days: int = DEFAULT_TOLERANCE_DAYS,
    ) -> ReconciliationResult:
        """Match ``lines`` against the payments of one trader."""
        if tolerance_days < 0:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "the date tolerance cannot be negative",
                details={"tolerance_days": tolerance_days},
            )
        trader = self.repos.traders.require_by_code(trader_code)
        if not lines:
            return ReconciliationResult(matches=[], tolerance_days=tolerance_days)
        first = min(line.value_date for line in lines)
        last = max(line.value_date for line in lines)
        tz = self.repos.session.timezone
        window_start = day_window(first - timedelta(days=tolerance_days), tz)[0]
        window_end = day_window(last + timedelta(days=tolerance_days), tz)[1]
        payments = self.repos.billing.payments_in_window(
            start=window_start, end=window_end, trader_id=trader.id, limit=MAX_WINDOW_PAYMENTS
        )
        # One payment can have two bank movements, on different dates. Match each once.
        returns = self.repos.billing.payments_in_window(
            start=window_start, end=window_end, trader_id=trader.id, reversals=True, limit=MAX_WINDOW_PAYMENTS
        )
        payments.extend(
            replace(p, received_at=p.reversed_at, amount=-p.amount)
            for p in returns
            if p.reversed_at is not None
        )
        return self._match(lines, payments, tolerance_days=tolerance_days)

    def _match(
        self,
        lines: Sequence[StatementLine],
        payments: Sequence[Payment],
        *,
        tolerance_days: int,
    ) -> ReconciliationResult:
        result = ReconciliationResult(matches=[], tolerance_days=tolerance_days)
        remaining = list(payments)
        for line in lines:
            within = [
                p
                for p in remaining
                if (p.amount.cents < 0) == (line.amount.cents < 0) and self._within(line, p, tolerance_days)
            ]
            same_reference = [
                p for p in within if normalise_reference(p.reference) == line.normalised_reference
            ]
            same_amount = [p for p in within if p.amount.cents == line.amount.cents]
            chosen, kind, note = self._choose(line, within, same_reference, same_amount)
            if chosen is not None:
                remaining.remove(chosen)
                if chosen.is_reversed and not kind.is_exception:
                    kind = MatchKind.RETURNED
                    note = "bank reversal" if chosen.amount.cents < 0 else "receipt subsequently returned"
            result.matches.append(Match(kind=kind, statement=line, payment=chosen, note=note))
        for payment in remaining:
            result.matches.append(
                Match(
                    kind=MatchKind.UNRECORDED_PAYMENT,
                    payment=payment,
                    note="recorded in the ledger but absent from the statement",
                )
            )
        return result

    def _choose(
        self,
        line: StatementLine,
        within: Sequence[Payment],
        same_reference: Sequence[Payment],
        same_amount: Sequence[Payment],
    ) -> tuple[Payment | None, MatchKind, str]:
        if line.normalised_reference:
            verdict = self._by_reference(line, same_reference)
            if verdict is not None:
                return verdict
        if len(same_amount) == 1:
            return same_amount[0], MatchKind.PROBABLE, "amount agrees and only one payment can match"
        if len(same_amount) > 1:
            return None, MatchKind.AMBIGUOUS, "several payments share this amount"
        if len(same_reference) == 1:
            return same_reference[0], MatchKind.AMOUNT_MISMATCH, "reference agrees but the amount differs"
        if not within:
            return None, MatchKind.UNMATCHED_STATEMENT, "no payment in the window"
        return None, MatchKind.UNMATCHED_STATEMENT, "no payment agrees on reference or amount"

    def _by_reference(
        self, line: StatementLine, same_reference: Sequence[Payment]
    ) -> tuple[Payment | None, MatchKind, str] | None:
        """The verdict a reference alone settles, or None to keep looking."""
        exact = [p for p in same_reference if p.amount.cents == line.amount.cents]
        if len(exact) == 1:
            return exact[0], MatchKind.MATCHED, "reference and amount agree"
        if len(exact) > 1:
            return None, MatchKind.AMBIGUOUS, "several payments share this reference and amount"
        return None

    def _within(self, line: StatementLine, payment: Payment, tolerance_days: int) -> bool:
        gap = abs((day_of(payment.received_at, self.repos.session.timezone) - line.value_date).days)
        return gap <= tolerance_days


__all__ = [
    "DEFAULT_TOLERANCE_DAYS",
    "Match",
    "MatchKind",
    "Reconciler",
    "ReconciliationResult",
    "StatementLine",
    "normalise_reference",
]
