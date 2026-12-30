"""Exchange rates and how old the one in force is.

Every declaration is converted at the rate that was in force when it was lodged, so a rate
nobody has refreshed does not fail loudly: it quietly moves the customs value, the duty and
the bill, in whatever direction the market went while the number sat there. This report
shows the rate in force for each currency, when it took effect, how many days ago that was,
and how many declarations depend on it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from dutyloom.clock import elapsed_days
from dutyloom.domain.context import Repos
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.fx_repo import RATE_SCALE

STALE_DAYS = 90


@dataclass(frozen=True)
class CurrencyLine:
    """The rate in force for one currency, and what depends on it."""

    currency: str
    rate: str
    effective_from: datetime
    age_days: int
    declarations: int

    @property
    def is_stale(self) -> bool:
        return self.age_days > STALE_DAYS

    def to_dict(self) -> dict[str, Any]:
        return {
            "currency": self.currency,
            "rate": self.rate,
            "effective_from": self.effective_from.isoformat(),
            "age_days": self.age_days,
            "declarations": self.declarations,
            "stale": self.age_days > STALE_DAYS,
        }


@dataclass(frozen=True)
class FxCoverReport:
    """The currencies, the oldest rate first, and the count that has gone stale."""

    lines: tuple[CurrencyLine, ...]
    as_of: datetime
    stale_days: int = STALE_DAYS

    @property
    def stale(self) -> int:
        return sum(1 for line in self.lines if line.age_days > self.stale_days)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "stale_days": self.stale_days,
            "currencies": len(self.lines),
            "stale": self.stale,
            "rows": [
                {
                    "currency": line.currency,
                    "rate": line.rate,
                    "effective_from": line.effective_from.isoformat(),
                    "age_days": line.age_days,
                    "declarations": line.declarations,
                    "stale": line.age_days > self.stale_days,
                }
                for line in self.lines
            ],
        }


def build(repos: Repos, *, stale_days: int = STALE_DAYS) -> FxCoverReport:
    """One row per currency that has a rate, the oldest first.

    Only currencies with a recorded rate appear: a currency with no rate cannot be declared
    against at all, and listing it here would suggest the ledger could convert it. The age
    is counted from the day the rate took effect, because that is the number a reviewer
    argues about, not the day it was typed in.
    """
    now = repos.session.clock.now()
    rates = repos.fx.all(limit=None)
    in_force: dict[str, Any] = {}
    for rate in rates:
        current = in_force.get(rate.currency)
        if current is None or rate.effective_from > current.effective_from:
            in_force[rate.currency] = rate
    declarations = repos.declarations.all(DeclarationFilter(limit=None))
    by_currency: dict[str, int] = {}
    for declaration in declarations:
        by_currency[declaration.currency] = by_currency.get(declaration.currency, 0) + 1
    lines = [
        CurrencyLine(
            currency=currency,
            rate=f"{rate.rate_micro / RATE_SCALE:.6f}",
            effective_from=rate.effective_from,
            age_days=elapsed_days(rate.effective_from, now, repos.session.timezone),
            declarations=by_currency.get(currency, 0),
        )
        for currency, rate in in_force.items()
    ]
    lines.sort(key=lambda line: (-line.age_days, line.currency))
    return FxCoverReport(lines=tuple(lines), as_of=now, stale_days=stale_days)
