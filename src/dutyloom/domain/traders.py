"""A trader's credit ceiling: how much duty they may owe at once.

A broker carries the duty for its clients until they pay, and the ceiling on that
carrying is a commercial fact agreed with the trader, not a rule of the customs
regime. It is recorded here so the ceiling is one number in one place: the file
that shows a trader's exposure and the guard that refuses a lodgement both read it
from the same column, and neither can drift from the other.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.spec.common import text_of
from dutyloom.spec.traders import Trader


@dataclass(frozen=True)
class TraderCredit:
    """One trader's ceiling, what is owed against it and the room left."""

    trader: Trader
    exposure: Money

    @property
    def limit(self) -> Money | None:
        return self.trader.credit_limit

    @property
    def headroom(self) -> Money | None:
        """Room left under the ceiling, or None when the trader has none."""
        if self.trader.credit_limit is None:
            return None
        return Money(max(0, self.trader.credit_limit.cents - self.exposure.cents))

    @property
    def over_limit(self) -> bool:
        """True when the duty owed is already past the ceiling."""
        return self.trader.credit_limit is not None and self.exposure.cents > self.trader.credit_limit.cents

    def to_dict(self) -> dict[str, Any]:
        limit = self.trader.credit_limit
        headroom = self.headroom
        return {
            "trader": self.trader.code,
            "credit_limit": limit.format(symbol="$") if limit else None,
            "exposure": self.exposure.format(symbol="$"),
            "headroom": headroom.format(symbol="$") if headroom is not None else None,
            "over_limit": self.over_limit,
        }


@dataclass(frozen=True)
class TraderBalance:
    """What a trader owes and what they are holding, side by side."""

    trader: Trader
    outstanding: Money
    credit: Money
    disputed: Money
    written_off: Money
    plans_outstanding: Money

    @property
    def net(self) -> Money:
        """What the trader owes once the credit they are holding is taken off."""
        return Money(self.outstanding.cents - self.credit.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader.code,
            "outstanding": self.outstanding.format(symbol="$"),
            "credit": self.credit.format(symbol="$"),
            "net": self.net.format(symbol="$"),
            "disputed": self.disputed.format(symbol="$"),
            "written_off": self.written_off.format(symbol="$"),
            "plans_outstanding": self.plans_outstanding.format(symbol="$"),
        }


class TraderBalanceService:
    """Reads one trader's whole position in a single answer."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def balance_for(self, trader_id: str) -> TraderBalance:
        """Outstanding duty, credit held, disputed amounts, write-offs and plans, together.

        The number a trader asks for on the phone is net: what they owe less the money the
        broker is holding for them. Reading it from four places at once is how two reports end
        up disagreeing, so the whole position is assembled here, from the same rules the
        reports use - outstanding from the assessments, credit from the payment ledger, and the
        rest from the records that own them.
        """
        trader = self.repos.traders.get(trader_id)
        outstanding = self.repos.assessments.outstanding_total(trader.id)
        credit = self.repos.billing.credit_balance(trader.id)
        disputed = Money(
            sum(
                self.repos.assessments.remaining_cents(dispute.assessment_id)
                for dispute in self.repos.disputes.for_trader(trader.id)
                if dispute.is_open
            )
        )
        written_off = Money(
            sum(claim.unrecovered.cents for claim in self.repos.write_offs.for_trader(trader.id))
        )
        plans = Money(
            sum(
                plan.outstanding.cents
                for plan in self.repos.plans.for_trader(trader.id)
                if not plan.is_cancelled and not plan.is_settled
            )
        )
        return TraderBalance(
            trader=trader,
            outstanding=outstanding,
            credit=credit,
            disputed=disputed,
            written_off=written_off,
            plans_outstanding=plans,
        )


class TraderDirectoryService:
    """Finds the account somebody is ringing about, with where it stands.

    The phone rings with a name, not a code, and the answer the desk needs is not only who the
    trader is: it is whether they can declare today, what they owe and what is holding them.
    The search reads the identity and then the position from the same rules the balance uses,
    so the answer to "who is this" and "where do they stand" cannot disagree.
    """

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def find(self, text: str, *, limit: int | None = None) -> dict[str, object]:
        """Every trader whose code, name, tax id, email or notes mention the text."""
        needle = text.strip()
        if not needle:
            raise DutyloomError(
                ErrorCode.INVALID_INPUT,
                "give something to search for: a code, a name or a reference",
            )
        rows = []
        for raw in self.repos.traders.search(needle, limit=limit):
            trader = self.repos.traders.get(text_of(raw, "id"))
            matched: list[str] = []
            for field in ("code", "name", "tax_id", "email", "notes"):
                value = raw[field]
                if value is not None and needle.lower() in str(value).lower():
                    matched.append(field)
            balance = TraderBalanceService(self.repos).balance_for(trader.id)
            rows.append(
                {
                    "trader": trader.code,
                    "name": trader.name,
                    "status": trader.status.value,
                    "can_declare": trader.can_declare,
                    "matched": matched,
                    "outstanding": balance.outstanding.format(symbol="$"),
                    "credit": balance.credit.format(symbol="$"),
                    "net": balance.net.format(symbol="$"),
                }
            )
        return {"query": needle, "found": len(rows), "rows": rows}


class TraderCreditService:
    """Reads a trader's credit position and moves the ceiling."""

    def __init__(self, repos: Repos) -> None:
        self.repos = repos

    def file_for(self, trader_id: str) -> TraderCredit:
        trader = self.repos.traders.get(trader_id)
        return TraderCredit(
            trader=trader,
            exposure=self.repos.assessments.outstanding_total(trader.id),
        )

    def set_limit(self, trader_id: str, *, limit: Money | None, reason: str | None = None) -> TraderCredit:
        """Set or clear the ceiling, refusing one already below what is owed.

        A ceiling set under the duty already outstanding is not a ceiling: the trader
        is over it the moment it is written, and every lodgement is refused for a
        reason nobody can act on. It is refused here and the trader is asked for a
        figure that covers what the file already shows, or for the money to bring the
        exposure down first.
        """
        trader = self.repos.traders.get(trader_id)
        exposure = self.repos.assessments.outstanding_total(trader.id)
        if limit is not None:
            if limit.cents <= 0:
                raise DutyloomError(
                    ErrorCode.INVALID_MONEY,
                    "a credit limit must be positive; clear it instead of setting zero",
                    details={"trader": trader.code},
                )
            if limit.cents < exposure.cents:
                raise DutyloomError(
                    ErrorCode.CONFLICT,
                    "the ceiling is below the duty this trader already owes",
                    details={
                        "trader": trader.code,
                        "exposure": exposure.format(),
                        "requested": limit.format(),
                    },
                )
        updated = self.repos.traders.set_credit_limit(trader.id, limit)
        self.repos.session.record(
            "trader",
            trader.id,
            "credit_limit",
            {
                "limit_cents": None if limit is None else limit.cents,
                "exposure_cents": exposure.cents,
                "reason": (reason or "").strip(),
            },
        )
        return TraderCredit(trader=updated, exposure=exposure)


__all__ = ["TraderCredit", "TraderCreditService"]
