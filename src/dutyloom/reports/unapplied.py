"""Money the broker is holding that no charge has claimed.

A payment is recorded when it arrives and applied to assessments afterwards, and the gap between
the two is the broker's liability: the trader's money is in the client account and nothing on the
file says which charge it settles. Money that sits there is the refund nobody made and the
declaration nobody matched, so it is worth a list of its own, oldest first, with how long it has
been held.

The rule is the ledger's: what is unapplied is the payment less what allocations took from it, and
a reversed payment holds nothing because the money went back. A payment already handed back as a
credit refund is not this list's business either - the refund reports own that trail - so the list
counts what is still in hand.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days, format_instant
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.spec.common import instant_of, int_of, optional_text_of, text_of


@dataclass(frozen=True)
class HeldPayment:
    """One payment still holding money, and how long it has been held."""

    payment_id: str
    reference: str
    trader: str
    method: str
    amount: Money
    unapplied: Money
    received_at: datetime
    days_held: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "payment": self.payment_id,
            "reference": self.reference,
            "trader": self.trader,
            "method": self.method,
            "amount": self.amount.format(symbol="$"),
            "unapplied": self.unapplied.format(symbol="$"),
            "received_at": format_instant(self.received_at),
            "days_held": self.days_held,
        }


@dataclass(frozen=True)
class TraderHold:
    """One trader's unapplied money, counted."""

    trader: str
    payments: int
    unapplied: Money
    oldest_days: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "payments": self.payments,
            "unapplied": self.unapplied.format(symbol="$"),
            "oldest_days": self.oldest_days,
        }


@dataclass(frozen=True)
class UnappliedReport:
    """Every payment still holding money, with the total per trader and overall."""

    as_of: datetime
    rows: tuple[HeldPayment, ...]
    traders: tuple[TraderHold, ...]
    total: Money

    @property
    def payments(self) -> int:
        return len(self.rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": format_instant(self.as_of),
            "payments": self.payments,
            "total": self.total.format(symbol="$"),
            "traders": [trader.to_dict() for trader in self.traders],
            "rows": [row.to_dict() for row in self.rows],
        }


def build(repos: Repos, *, limit: int | None = None) -> UnappliedReport:
    """Read every payment still holding money and total it per trader."""
    now = repos.session.clock.now()
    rows: list[HeldPayment] = []
    for raw in repos.billing.unapplied_all(limit=limit):
        # The row is read the way every repo reads one: an integer column is an integer and an
        # instant column is an instant, and a row that says otherwise is corrupt, not lenient.
        received_at = instant_of(raw, "received_at")
        rows.append(
            HeldPayment(
                payment_id=text_of(raw, "payment_id"),
                reference=optional_text_of(raw, "reference") or text_of(raw, "payment_id"),
                trader=text_of(raw, "trader"),
                method=text_of(raw, "method"),
                amount=Money(int_of(raw, "amount_cents")),
                unapplied=Money(int_of(raw, "unapplied_cents")),
                received_at=received_at,
                days_held=elapsed_days(received_at, now, repos.session.timezone),
            )
        )
    per_trader: dict[str, list[HeldPayment]] = {}
    for row in rows:
        per_trader.setdefault(row.trader, []).append(row)
    traders = tuple(
        sorted(
            (
                TraderHold(
                    trader=trader,
                    payments=len(held),
                    unapplied=Money(sum(payment.unapplied.cents for payment in held)),
                    oldest_days=max(payment.days_held for payment in held),
                )
                for trader, held in per_trader.items()
            ),
            key=lambda hold: (-hold.unapplied.cents, hold.trader),
        )
    )
    total = Money(sum(row.unapplied.cents for row in rows))
    return UnappliedReport(as_of=now, rows=tuple(rows), traders=traders, total=total)
