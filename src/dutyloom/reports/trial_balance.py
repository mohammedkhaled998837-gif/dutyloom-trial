"""One page that says what moved and where the ledger stands.

The statement answers this for one trader; aging answers it for the money still owed.
Neither answers it for the business, which is the question an accountant asks at the end
of a period: how much was charged, how much came in, how much went back out, how much
was abandoned, and what is left on the books at the end.

The closing position is not computed by adding the movements up and hoping. It is read
from the same rules every other report reads - outstanding duty less the credit held -
and a test holds the two against each other, which is what makes this page a
reconciliation rather than another total.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from dutyloom.domain.context import Repos
from dutyloom.domain.trader_statement import account_entries
from dutyloom.money import Money
from dutyloom.store.traders_repo import TraderFilter

if TYPE_CHECKING:
    from dutyloom.reports.month_close import MonthWindow


@dataclass(frozen=True)
class Movement:
    """One kind of movement: how many, and how much."""

    kind: str
    count: int
    total: Money

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "count": self.count, "total": self.total.format(symbol="$")}


@dataclass(frozen=True)
class TrialBalance:
    """Every movement in a period, and the position at the end of it."""

    since: datetime | None
    until: datetime | None
    movements: tuple[Movement, ...]
    outstanding: Money
    credit: Money
    written_off: Money
    opening: Money
    open_count: int

    def movement(self, kind: str) -> Movement:
        return next((row for row in self.movements if row.kind == kind), Movement(kind, 0, Money.zero()))

    def figures(self) -> dict[str, str]:
        return {
            "opening": self.opening.format(symbol="$"),
            "closing": self.closing.format(symbol="$"),
            **{
                name: self.movement(name).total.format(symbol="$")
                for name in (
                    "charges",
                    "amendments",
                    "voids",
                    "receipts",
                    "reversals",
                    "write_offs",
                    "restores",
                    "recoveries",
                    "refunds",
                    "credit_refunds",
                    "drawbacks",
                )
            },
        }

    @property
    def closing(self) -> Money:
        """What is still owed at the end, less the money the broker is holding.

        Negative when the broker holds more than is owed, because that is the answer: clamping at
        zero made an account a hundred in credit read as settled, and it disagreed with the
        statement and the trader's own balance beside it (defect 13).
        """
        return Money(self.outstanding.cents - self.credit.cents)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.figures(),
            "since": self.since.isoformat() if self.since else None,
            "until": self.until.isoformat() if self.until else None,
            "movements": [movement.to_dict() for movement in self.movements],
            "outstanding": self.outstanding.format(symbol="$"),
            "credit": self.credit.format(symbol="$"),
            "written_off": self.written_off.format(symbol="$"),
        }


def _movement(kind: str, amounts: list[Money]) -> Movement:
    total = Money.zero()
    for amount in amounts:
        total = Money(total.cents + amount.cents)
    return Movement(kind=kind, count=len(amounts), total=total)


def build(
    repos: Repos,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    trader_id: str | None = None,
) -> TrialBalance:
    """The same dated entries as the statements, with a position as of the cutoff."""
    stop = until or datetime.max.replace(tzinfo=timezone.utc)
    balances = repos.assessments.balances_before(stop, trader_id)
    outstanding = Money(sum(due.cents for due in balances.values()))
    movements: dict[str, list[Money]] = {
        kind: [] for kind in ("charge", "receipt", "reversal", "refund", "write_off", "credit_refund")
    }
    abandoned = 0
    credit = Money.zero()
    opening = Money.zero()
    traders = [repos.traders.get(trader_id)] if trader_id else repos.traders.all(TraderFilter(limit=None))
    for trader in traders:
        credit += repos.billing.credit_balance(trader.id, until=until)
        for at, kind, _, amount in account_entries(repos, trader.id, until=stop):
            if kind in ("write_off", "restore", "recovery"):
                abandoned -= amount.cents
            if since is not None and at < since:
                opening += amount
            else:
                movements.setdefault(kind, []).append(amount if kind == "amendment" else abs(amount))

    return TrialBalance(
        since=since,
        until=until,
        movements=tuple(
            _movement("recoveries" if kind == "recovery" else kind + "s", amounts)
            for kind, amounts in movements.items()
        ),
        outstanding=outstanding,
        credit=credit,
        written_off=Money(abandoned),
        opening=opening,
        open_count=sum(m.cents > 0 for m in balances.values()),
    )


def window_of(window: MonthWindow) -> tuple[datetime, datetime]:
    """The bounds of a month, for a caller that has a month in mind."""
    return window.starts_at, window.ends_at


__all__ = ["Movement", "TrialBalance", "build", "window_of"]
