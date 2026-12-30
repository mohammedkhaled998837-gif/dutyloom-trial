"""``dutyloom report day``: the cash-up at the end of a working day.

The month close is the figure an operator signs; the day book is the one they read before they go
home. It is a separate command rather than a flag on the close because the two are read at different
times by different people, and because the day window has its own trap: on a desk two hours ahead of
UTC, the last two hours of the evening belong to the day the desk worked, not to tomorrow.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_trader
from dutyloom.periods import DayWindow
from dutyloom.reports import day_book


def register_report_day(group: click.Group) -> None:
    """Add the day book to the reports group."""

    @group.command("day")
    @click.option(
        "--day", "day_text", default=None, help="The day to read, as YYYY-MM-DD. Defaults to today."
    )
    @click.option("--trader", "trader_code", default=None, help="Only this trader's day.")
    @click.option("--by-trader", is_flag=True, help="Fold the day per trader instead of per figure.")
    @click.pass_context
    def report_day(ctx: click.Context, day_text: str | None, trader_code: str | None, by_trader: bool) -> int:
        """First charges, signed amendments, voids and cash on one working day."""
        app = app_of(ctx)
        with app.read() as repos:
            window = (
                DayWindow.parse(day_text, tz=app.settings.tz())
                if day_text
                else DayWindow.today(repos.today(), tz=app.settings.tz())
            )
            trader_id = require_trader(repos, trader_code).id if trader_code else None
            if by_trader:
                matrix = day_book.build_by_trader(repos, window, trader_id=trader_id)
                return emit_payload(ctx, matrix.to_dict(), title="day book by trader")
            report = day_book.build(repos, window, trader_id=trader_id)
        payload = report.to_dict()
        # The row is the same answer without the row list, so the table view and the JSON agree.
        payload["rows"] = [report.to_dict()]
        return emit_payload(ctx, payload, title="day book")

    @group.command("week")
    @click.option("--days", type=int, default=7, show_default=True, help="How many days back to read.")
    @click.option("--ending", "ending_text", default=None, help="The last day, as YYYY-MM-DD.")
    @click.option("--by-trader", is_flag=True, help="Fold the run per trader instead of per day.")
    @click.pass_context
    def report_week(ctx: click.Context, days: int, ending_text: str | None, by_trader: bool) -> int:
        """Daily charges, amendments and voids, with opening and closing for the run."""
        app = app_of(ctx)
        with app.read() as repos:
            window = (
                DayWindow.parse(ending_text, tz=app.settings.tz())
                if ending_text
                else DayWindow.today(repos.today(), tz=app.settings.tz())
            )
            if by_trader:
                folded = day_book.build_range_by_trader(repos, window, days)
                payload = folded.to_dict()
                payload["days"] = days
                return emit_payload(ctx, payload, title="day book, by trader")
            run = day_book.build_range(repos, window, days)
        return emit_payload(ctx, run.to_dict(), title="day book, by day")
