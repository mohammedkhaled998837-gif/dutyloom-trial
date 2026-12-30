"""What the broker gave up on this month, and what came back.

A write-off is a decision, not a movement: no money left the account when a debt was
abandoned, and the day it is abandoned is the day the ledger stops expecting it. A
recovery is the opposite surprise - money for a debt already given up.

The two are reported apart, and never netted into one figure. A month where a
$10,000 debt was written off and an older $10,000 debt was recovered nets to zero
and is a very different month from one where nothing happened at all: one is a
decision somebody made and the other is money that arrived. Netting them would hide
both.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.reports.month_close import MonthWindow
from dutyloom.store.audit_repo import AuditFilter

RECOVERED_ACTION = "recover"
BASIS_POINTS = 10_000
UNSTATED = "unstated"


def reason_of(text: str | None) -> str:
    """The key two write-offs are grouped under.

    The reason on a write-off is free text typed by whoever made the decision, so
    "Customer vanished" and "customer  vanished " are the same decision written twice.
    Case and runs of whitespace are folded away; nothing else is touched, because the
    words themselves are the point and a keyword match would invent a taxonomy the
    ledger never agreed to. An empty reason is a row of its own rather than being
    dropped: a write-off with no stated reason is worth counting.
    """
    if text is None:
        return UNSTATED
    folded = " ".join(text.split()).casefold()
    return folded or UNSTATED


@dataclass(frozen=True)
class ReasonLine:
    """One stated reason and what it cost in the window."""

    reason: str
    count: int
    written_off: Money
    traders: int
    share_bp: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "count": self.count,
            "written_off": self.written_off.format(symbol="$"),
            "traders": self.traders,
            "share_bp": self.share_bp,
        }


@dataclass(frozen=True)
class AbandonedLine:
    """One trader's abandoned and recovered amounts in the window."""

    trader: str
    written_off: Money
    recovered: Money
    count: int

    @property
    def still_abandoned(self) -> Money:
        return Money(max(0, self.written_off.cents - self.recovered.cents))

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "written_off": self.written_off.format(symbol="$"),
            "recovered": self.recovered.format(symbol="$"),
            "still_abandoned": self.still_abandoned.format(symbol="$"),
            "count": self.count,
        }


@dataclass(frozen=True)
class WriteOffReport:
    """One month of abandoned balances and recoveries."""

    window: MonthWindow
    written_off: Money
    recovered: Money
    written_count: int
    recovered_count: int
    lines: tuple[AbandonedLine, ...]
    reasons: tuple[ReasonLine, ...] = ()

    @property
    def net(self) -> Money:
        """Abandoned less recovered: a number to explain, never to rely on alone."""
        return Money(self.written_off.cents - self.recovered.cents)

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "written_off": self.written_off.format(symbol="$"),
                "recovered": self.recovered.format(symbol="$"),
                "net": self.net.format(symbol="$"),
                "written_count": self.written_count,
                "recovered_count": self.recovered_count,
                "traders": len(self.lines),
                "reasons": [reason.to_dict() for reason in self.reasons],
            }
        )
        return payload


def _recoveries(repos: Repos, window: MonthWindow) -> list[tuple[str, str, Money]]:
    """Recovery events in the window, as (write-off id, trader id, amount).

    A recovery has no table of its own: it is a movement recorded on the write-off it
    came against, and the audit trail is where that movement is dated.
    """
    events = repos.audit.all(AuditFilter(entity="write_off", since=window.starts_at, limit=None))
    found: list[tuple[str, str, Money]] = []
    for event in events:
        if event.action != RECOVERED_ACTION or event.at > window.ends_at:
            continue
        amount = event.payload.get("amount_cents")
        if not isinstance(amount, int):
            continue
        written = repos.write_offs.get(event.entity_id)
        found.append((event.entity_id, written.trader_id, Money(amount)))
    return found


def build(
    repos: Repos,
    window: MonthWindow,
    *,
    trader_id: str | None = None,
    reason: str | None = None,
) -> WriteOffReport:
    """Build the abandonment view for one month, for one trader or for everything.

    ``reason`` narrows to one stated reason, compared through the same fold the grouping
    uses, so ``--reason "Customer Gone"`` finds the write-off typed ``customer gone``. A
    recovery follows its own write-off: asking about one reason does not bring back money
    that came in against a different one.
    """
    written = repos.write_offs.in_window(start=window.starts_at, end=window.ends_at)
    if trader_id is not None:
        written = [row for row in written if row.trader_id == trader_id]
    wanted = reason_of(reason) if reason is not None else None
    if wanted is not None:
        written = [row for row in written if reason_of(row.reason) == wanted]
    recovered = _recoveries(repos, window)
    if trader_id is not None:
        recovered = [row for row in recovered if row[1] == trader_id]
    if wanted is not None:
        allowed = {row.id for row in written}
        recovered = [row for row in recovered if row[0] in allowed]

    written_cents: dict[str, int] = {}
    recovered_cents: dict[str, int] = {}
    counts: dict[str, int] = {}
    for row in written:
        written_cents[row.trader_id] = written_cents.get(row.trader_id, 0) + row.amount.cents
        counts[row.trader_id] = counts.get(row.trader_id, 0) + 1
    for _, recovered_trader, amount in recovered:
        recovered_cents[recovered_trader] = recovered_cents.get(recovered_trader, 0) + amount.cents

    traders = {trader: repos.traders.get(trader).code for trader in set(written_cents) | set(recovered_cents)}
    lines = tuple(
        AbandonedLine(
            trader=traders[trader],
            written_off=Money(written_cents.get(trader, 0)),
            recovered=Money(recovered_cents.get(trader, 0)),
            count=counts.get(trader, 0),
        )
        for trader in sorted(traders, key=lambda key: traders[key])
    )
    written_total = Money(sum(row.amount.cents for row in written))
    recovered_total = Money(sum(amount.cents for _, _, amount in recovered))
    return WriteOffReport(
        window=window,
        written_off=written_total,
        recovered=recovered_total,
        written_count=len(written),
        recovered_count=len(recovered),
        lines=lines,
        reasons=reasons_of(written, written_total),
    )


def reasons_of(rows: list[Any], total: Money) -> tuple[ReasonLine, ...]:
    """Fold the written-off rows into one line per stated reason, biggest first.

    ``rows`` are the write-off records themselves, so a caller can reuse them for the
    trader view and the reason view in the same pass instead of reading the table twice.
    ``share_bp`` is the reason's part of the money abandoned, in basis points, which is
    the number that survives a month being larger than last month.
    """
    counts: dict[str, int] = {}
    cents: dict[str, int] = {}
    traders: dict[str, set[str]] = {}
    labels: dict[str, str] = {}
    for row in rows:
        key = reason_of(row.reason)
        labels.setdefault(key, " ".join((row.reason or "").split()) or UNSTATED)
        counts[key] = counts.get(key, 0) + 1
        cents[key] = cents.get(key, 0) + row.amount.cents
        traders.setdefault(key, set()).add(row.trader_id)
    total_cents = total.cents
    lines = [
        ReasonLine(
            reason=labels[key],
            count=counts[key],
            written_off=Money(cents[key]),
            traders=len(traders[key]),
            share_bp=(cents[key] * BASIS_POINTS // total_cents) if total_cents else 0,
        )
        for key in counts
    ]
    return tuple(sorted(lines, key=lambda line: (-line.written_off.cents, line.reason)))


def current_window(today: date) -> MonthWindow:
    """The month a date falls in, for a caller that has no month in mind."""
    return MonthWindow(year=today.year, month=today.month)


__all__ = [
    "AbandonedLine",
    "ReasonLine",
    "WriteOffReport",
    "build",
    "current_window",
    "reason_of",
    "reasons_of",
]
