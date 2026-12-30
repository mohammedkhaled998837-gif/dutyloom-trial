"""The day book: what the desk did today, and where it stands at the end of it.

The month close answers what the books say at a month end. This answers the smaller, more frequent
question an operator asks at six: what did we lodge, what did we collect, what came back, what was
abandoned - today, on the desk's own calendar - and what is still owed now that the day is over.

Every figure is read through the same rules the standing reports use: the charge comes from the
assessment, the collection from the payments actually received, and the closing position from
`balance_for`, so a day book that disagrees with the ageing report is a bug in one of them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.periods import DayWindow


@dataclass(frozen=True)
class DayCount:
    """A count and a total, the shape every line of the day book takes."""

    count: int
    total: Money

    def to_dict(self) -> dict[str, object]:
        return {"count": self.count, "total": self.total.format(symbol="$")}


@dataclass(frozen=True)
class QuotaDay:
    """One quota the day drew on, and how much room it gave up."""

    quota: str
    heading: str
    quantity: str
    lines: int
    declarations: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "quota": self.quota,
            "heading": self.heading,
            "quantity": self.quantity,
            "lines": self.lines,
            "declarations": self.declarations,
        }


@dataclass(frozen=True)
class HeadingDay:
    """One heading and what the day charged against it."""

    heading: str
    duty: Money
    lines: int
    declarations: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading,
            "duty": self.duty.format(symbol="$"),
            "lines": self.lines,
            "declarations": self.declarations,
        }


@dataclass(frozen=True)
class DayBook:
    """One day, counted, with the position it left behind."""

    window: DayWindow
    lodged: DayCount
    assessed: DayCount
    collected: DayCount
    refunded: DayCount
    written_off: DayCount
    outstanding: DayCount
    traders: tuple[str, ...] = field(default_factory=tuple)
    quota: tuple[QuotaDay, ...] = field(default_factory=tuple)
    headings: tuple[HeadingDay, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "lodged": self.lodged.to_dict(),
                "assessed": self.assessed.to_dict(),
                "collected": self.collected.to_dict(),
                "refunded": self.refunded.to_dict(),
                "written_off": self.written_off.to_dict(),
                "outstanding": self.outstanding.to_dict(),
                "traders": list(self.traders),
                "quota": [row.to_dict() for row in self.quota],
                "headings": [row.to_dict() for row in self.headings],
            }
        )
        return payload


@dataclass(frozen=True)
class TraderDay:
    """One trader's share of the day: the same six figures, for one account."""

    trader: str
    lodged: DayCount
    assessed: DayCount
    collected: DayCount
    refunded: DayCount
    written_off: DayCount
    outstanding: DayCount

    def to_dict(self) -> dict[str, Any]:
        return {
            "trader": self.trader,
            "lodged": self.lodged.to_dict(),
            "assessed": self.assessed.to_dict(),
            "collected": self.collected.to_dict(),
            "refunded": self.refunded.to_dict(),
            "written_off": self.written_off.to_dict(),
            "outstanding": self.outstanding.to_dict(),
        }


@dataclass(frozen=True)
class DayMatrix:
    """The day folded per trader, largest exposure first."""

    window: DayWindow
    rows: tuple[TraderDay, ...]

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "traders": len(self.rows),
                "grand_total": _sum([row.outstanding.total for row in self.rows]).format(symbol="$"),
                "rows": [row.to_dict() for row in self.rows],
            }
        )
        return payload


@dataclass(frozen=True)
class DayRange:
    """A run of days, each counted on its own, oldest first."""

    window: DayWindow
    days: int
    rows: tuple[DayBook, ...]

    def total(self) -> DayBook:
        """The run added up, so a week can be read as one line as well as seven."""
        return DayBook(
            window=self.window,
            lodged=DayCount(
                count=sum(day.lodged.count for day in self.rows),
                total=Money.zero(),
            ),
            assessed=DayCount(
                count=sum(day.assessed.count for day in self.rows),
                total=_sum([day.assessed.total for day in self.rows]),
            ),
            collected=DayCount(
                count=sum(day.collected.count for day in self.rows),
                total=_sum([day.collected.total for day in self.rows]),
            ),
            refunded=DayCount(
                count=sum(day.refunded.count for day in self.rows),
                total=_sum([day.refunded.total for day in self.rows]),
            ),
            written_off=DayCount(
                count=sum(day.written_off.count for day in self.rows),
                total=_sum([day.written_off.total for day in self.rows]),
            ),
            outstanding=DayCount(
                count=sum(day.outstanding.count for day in self.rows),
                total=_sum([day.outstanding.total for day in self.rows]),
            ),
            traders=tuple(sorted({code for day in self.rows for code in day.traders})),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = self.window.to_dict()
        payload.update(
            {
                "days": self.days,
                "total": self.total().to_dict(),
                "rows": [day.to_dict() for day in self.rows],
            }
        )
        return payload


def build_range(repos: Repos, window: DayWindow, days: int) -> DayRange:
    """Read a run of days ending on ``window``, oldest first.

    A week is not one long window: a desk reads it day by day, because the question "which day was
    slow" is the reason to look at a week at all. The run carries its own total so the same answer
    serves both readings.
    """
    if days < 1:
        raise DutyloomError(ErrorCode.INVALID_PERIOD, "a run of days must last at least one day")
    windows = [window.previous(days - 1 - index) for index in range(days)]
    return DayRange(window=window, days=days, rows=tuple(build(repos, day) for day in windows))


def build_range_by_trader(repos: Repos, window: DayWindow, days: int) -> DayMatrix:
    """The run of days folded per trader: who did the week's business, and who owes for it.

    The daily fold answers "who do I chase today"; this answers "who did the week". The window on the
    answer is the last day of the run, and ``days`` says how far back the fold reached, so a week and a
    day read the same way and cannot be confused for each other.
    """
    if days < 1:
        raise DutyloomError(ErrorCode.INVALID_PERIOD, "a run of days must last at least one day")
    windows = [window.previous(days - 1 - index) for index in range(days)]
    codes: dict[str, str] = {}
    totals: dict[str, dict[str, DayCount]] = {}
    for trader in repos.traders.every():
        codes[trader.id] = trader.code
    for trader_id, code in codes.items():
        running = {
            "lodged": DayCount(count=0, total=Money.zero()),
            "assessed": DayCount(count=0, total=Money.zero()),
            "collected": DayCount(count=0, total=Money.zero()),
            "refunded": DayCount(count=0, total=Money.zero()),
            "written_off": DayCount(count=0, total=Money.zero()),
            "outstanding": DayCount(count=0, total=Money.zero()),
        }
        seen = False
        for day in windows:
            book = build(repos, day, trader_id=trader_id)
            if (
                book.lodged.count
                or book.assessed.count
                or book.collected.count
                or book.refunded.count
                or book.written_off.count
            ):
                seen = True
            running["lodged"] = DayCount(
                count=running["lodged"].count + book.lodged.count,
                total=running["lodged"].total,
            )
            for key in ("assessed", "collected", "refunded", "written_off", "outstanding"):
                running[key] = DayCount(
                    count=running[key].count + getattr(book, key).count,
                    total=Money(running[key].total.cents + getattr(book, key).total.cents),
                )
        if not seen:
            continue
        totals[code] = running
    rows = [
        TraderDay(
            trader=code,
            lodged=counts["lodged"],
            assessed=counts["assessed"],
            collected=counts["collected"],
            refunded=counts["refunded"],
            written_off=counts["written_off"],
            outstanding=counts["outstanding"],
        )
        for code, counts in totals.items()
    ]
    rows.sort(key=lambda row: (-row.outstanding.total.cents, row.trader))
    return DayMatrix(window=window, rows=tuple(rows))


def build_by_trader(repos: Repos, window: DayWindow, *, trader_id: str | None = None) -> DayMatrix:
    """The day, folded per trader.

    A trader with two declarations in one day is one line here, not two: the question the fold
    answers is "who do I chase", and the answer is an account, not a document.
    """
    codes: dict[str, str] = {}
    rows: list[TraderDay] = []
    for trader in repos.traders.every():
        if trader_id is None or trader.id == trader_id:
            codes[trader.id] = trader.code
    for owner, code in sorted(codes.items(), key=lambda pair: pair[1]):
        # cap:ok the day book takes no page: every trader's day is folded in full
        book = build(repos, window, trader_id=owner)
        if (
            book.lodged.count == 0
            and book.assessed.count == 0
            and book.collected.count == 0
            and book.refunded.count == 0
            and book.written_off.count == 0
        ):
            continue
        rows.append(
            TraderDay(
                trader=code,
                lodged=book.lodged,
                assessed=book.assessed,
                collected=book.collected,
                refunded=book.refunded,
                written_off=book.written_off,
                outstanding=book.outstanding,
            )
        )
    rows.sort(key=lambda row: (-row.outstanding.total.cents, row.trader))
    return DayMatrix(window=window, rows=tuple(rows))


def _sum(amounts: list[Money]) -> Money:
    return Money(sum(amount.cents for amount in amounts))


def build(repos: Repos, window: DayWindow, *, trader_id: str | None = None) -> DayBook:
    """Read one day out of the ledger."""
    start, end = window.starts_at, window.ends_at
    lodged = repos.declarations.lodged_in_window(start=start, end=end, trader_id=trader_id)
    payments = repos.billing.payments_in_window(start=start, end=end, trader_id=trader_id)
    received = payments
    refunds = repos.refunds.paid_in_window(start=start, end=end, trader_id=trader_id)
    write_offs = repos.write_offs.in_window(start=start, end=end, trader_id=trader_id)
    charges = repos.assessments.created_in_window(start=start, end=end, trader_id=trader_id)
    consumed = [
        QuotaDay(
            quota=row.quota,
            heading=row.heading,
            quantity=row.quantity.format(),
            lines=row.lines,
            declarations=row.declarations,
        )
        for row in repos.quotas.consumed_in_window(start=start, end=end, trader_id=trader_id)
    ]
    by_heading = [
        HeadingDay(
            heading=row.heading,
            duty=row.duty,
            lines=row.lines,
            declarations=row.declarations,
        )
        for row in repos.assessments.duty_by_heading_in_window(start=start, end=end, trader_id=trader_id)
    ]
    balances = repos.assessments.balances_before(end, trader_id)
    outstanding = [balances.get(charge.id, Money.zero()) for charge in charges]
    return DayBook(
        window=window,
        lodged=DayCount(count=len(lodged), total=Money.zero()),
        assessed=DayCount(count=len(charges), total=_sum([charge.total for charge in charges])),
        collected=DayCount(count=len(received), total=_sum([payment.amount for payment in received])),
        refunded=DayCount(count=len(refunds), total=_sum([claim.amount for claim in refunds])),
        written_off=DayCount(count=len(write_offs), total=_sum([row.amount for row in write_offs])),
        outstanding=DayCount(count=len(charges), total=_sum(outstanding)),
        traders=tuple(sorted({declaration.trader_id for declaration in lodged})),
        quota=tuple(consumed),
        headings=tuple(by_heading),
    )
