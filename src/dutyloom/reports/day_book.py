"""The day book: what the desk did today, and where it stands at the end of it.

The month close answers what the books say at a month end. This answers the smaller, more frequent
question an operator asks at six: what did we lodge, what did we collect, what came back, what was
abandoned - today, on the desk's own calendar - and what is still owed now that the day is over.

First lodgements, signed corrections and voids use the same events as the month close.
Outstanding follows the day's new charges. Closing is the position of the whole account.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.domain.trader_statement import charge_changes
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.periods import DayWindow
from dutyloom.reports import trial_balance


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
class DayFigures:
    """The same accounting period for the desk or a single trader."""

    book: trial_balance.TrialBalance
    outstanding: DayCount

    def line(self, kind: str) -> DayCount:
        movement = self.book.movement(kind)
        return DayCount(movement.count, movement.total)

    @property
    def lodged(self) -> DayCount:
        return DayCount(self.assessed.count, Money.zero())

    @property
    def assessed(self) -> DayCount:
        return self.line("charges")

    @property
    def collected(self) -> DayCount:
        return self.line("receipts")

    @property
    def refunded(self) -> DayCount:
        return self.line("refunds")

    @property
    def written_off(self) -> DayCount:
        return self.line("write_offs")

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.book.figures(),
            "lodged": self.lodged.to_dict(),
            "assessed": self.assessed.to_dict(),
            "amendments": self.line("amendments").to_dict(),
            "voids": self.line("voids").to_dict(),
            "collected": self.collected.to_dict(),
            "refunded": self.refunded.to_dict(),
            "written_off": self.written_off.to_dict(),
            "outstanding": self.outstanding.to_dict(),
        }


@dataclass(frozen=True)
class DayBook(DayFigures):
    """One day, counted, with the position it left behind."""

    window: DayWindow
    traders: tuple[str, ...] = field(default_factory=tuple)
    quota: tuple[QuotaDay, ...] = field(default_factory=tuple)
    headings: tuple[HeadingDay, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.window.to_dict(),
            **super().to_dict(),
            "traders": list(self.traders),
            "quota": [row.to_dict() for row in self.quota],
            "headings": [row.to_dict() for row in self.headings],
        }


@dataclass(frozen=True)
class TraderDay(DayFigures):
    """One trader's share of the day."""

    trader: str

    def to_dict(self) -> dict[str, Any]:
        return {"trader": self.trader, **super().to_dict()}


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

    book: trial_balance.TrialBalance

    def total(self) -> DayBook:
        """Sum daily cohorts, but take opening and closing only once for the run."""
        return DayBook(
            window=self.window,
            book=self.book,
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


def build_range(repos: Repos, window: DayWindow, days: int, *, trader_id: str | None = None) -> DayRange:
    """Read a run of days ending on ``window``, oldest first.

    A week is not one long window: a desk reads it day by day, because the question "which day was
    slow" is the reason to look at a week at all. The run carries its own total so the same answer
    serves both readings.
    """
    if days < 1:
        raise DutyloomError(ErrorCode.INVALID_PERIOD, "a run of days must last at least one day")
    windows = [window.previous(days - 1 - index) for index in range(days)]
    rows = tuple(build(repos, day, trader_id=trader_id) for day in windows)
    book = (
        rows[0].book
        if days == 1
        else trial_balance.build(repos, since=windows[0].starts_at, until=window.ends_at, trader_id=trader_id)
    )
    return DayRange(window=window, days=days, rows=rows, book=book)


def build_range_by_trader(
    repos: Repos, window: DayWindow, days: int, *, trader_id: str | None = None
) -> DayMatrix:
    """The run of days folded per trader: who did the week's business, and who owes for it.

    The daily fold answers "who do I chase today"; this answers "who did the week". The window on the
    answer is the last day of the run, and ``days`` says how far back the fold reached, so a week and a
    day read the same way and cannot be confused for each other.
    """
    if days < 1:
        raise DutyloomError(ErrorCode.INVALID_PERIOD, "a run of days must last at least one day")
    rows = []
    for trader in repos.traders.every():
        if trader_id is not None and trader.id != trader_id:
            continue
        total = build_range(repos, window, days, trader_id=trader.id).total()
        if any(m.count for m in total.book.movements):
            rows.append(TraderDay(total.book, total.outstanding, trader.code))
    rows.sort(key=lambda row: (-row.outstanding.total.cents, row.trader))
    return DayMatrix(window=window, rows=tuple(rows))


def build_by_trader(repos: Repos, window: DayWindow, *, trader_id: str | None = None) -> DayMatrix:
    """One account per line."""
    return build_range_by_trader(repos, window, 1, trader_id=trader_id)


def _sum(amounts: list[Money]) -> Money:
    return Money(sum(amount.cents for amount in amounts))


def build(repos: Repos, window: DayWindow, *, trader_id: str | None = None) -> DayBook:
    """Read one day out of the ledger."""
    start, end = window.starts_at, window.ends_at
    book = trial_balance.build(repos, since=start, until=end, trader_id=trader_id)
    # Keep the original heading mix even if the charge is subsequently replaced or voided.
    owners = set()
    lodged = set()
    duties: dict[str, list[Money]] = {}
    declarations: dict[str, set[str]] = {}
    for trader in repos.traders.every():
        if trader_id is not None and trader.id != trader_id:
            continue
        for at, kind, _, _, new in charge_changes(repos, trader.id, end):
            if at < start or kind != "charge" or new is None:
                continue
            owners.add(trader.id)
            lodged.add(new.declaration_id)
            for line in repos.assessments.lines(new.id):
                duties.setdefault(line.heading_code, []).append(line.duty)
                declarations.setdefault(line.heading_code, set()).add(new.declaration_id)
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
        HeadingDay(code, _sum(values), len(values), len(declarations[code]))
        for code, values in duties.items()
    ]
    by_heading.sort(key=lambda row: (-row.duty.cents, row.heading))
    balances = repos.assessments.balances_before(end, trader_id)
    outstanding = [
        balances[charge.id]
        for charge in repos.assessments.finalised_in_window(start=start, end=end, trader_id=trader_id)
        if charge.declaration_id in lodged
    ]
    return DayBook(
        window=window,
        book=book,
        outstanding=DayCount(count=len(lodged), total=_sum(outstanding)),
        traders=tuple(sorted(owners)),
        quota=tuple(consumed),
        headings=tuple(by_heading),
    )
