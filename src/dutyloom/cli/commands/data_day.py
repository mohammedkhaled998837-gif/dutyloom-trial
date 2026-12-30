"""``dutyloom data export-day``: the cash-up as a file.

Its own module for the same reason the other export modules have one: the data module is at the size a
reviewer can hold, and this command is a thin door onto `io.day_export`.
"""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.io.day_export import export_day, export_range
from dutyloom.periods import DayWindow


def register_data_day(group: click.Group) -> None:
    """Add the day export to the data group."""

    @group.command("export-day")
    @click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
    @click.option("--day", "day_text", default=None, help="The day to export, as YYYY-MM-DD.")
    @click.option("--force", is_flag=True, help="Replace the file if it is already there.")
    @click.pass_context
    def data_export_day(ctx: click.Context, path: Path, day_text: str | None, force: bool) -> int:
        """Export the day book: one row per trader, plus the day's total."""
        app = app_of(ctx)
        with app.write() as repos:
            window = (
                DayWindow.parse(day_text, tz=app.settings.tz())
                if day_text
                else DayWindow.today(repos.today(), tz=app.settings.tz())
            )
            result = export_day(repos, path, window, force=force)
        return emit_payload(
            ctx,
            {"rows": [result.to_dict()], "path": str(result.path), "day": window.label},
            title="export",
        )

    @group.command("export-week")
    @click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
    @click.option("--days", type=int, default=7, show_default=True, help="How many days back to write.")
    @click.option("--ending", "ending_text", default=None, help="The last day, as YYYY-MM-DD.")
    @click.option("--force", is_flag=True, help="Replace the file if it is already there.")
    @click.pass_context
    def data_export_week(
        ctx: click.Context, path: Path, days: int, ending_text: str | None, force: bool
    ) -> int:
        """Export a run of days: one row per day, plus the run's total."""
        app = app_of(ctx)
        with app.write() as repos:
            window = (
                DayWindow.parse(ending_text, tz=app.settings.tz())
                if ending_text
                else DayWindow.today(repos.today(), tz=app.settings.tz())
            )
            result = export_range(repos, path, window, days, force=force)
        return emit_payload(
            ctx,
            {"rows": [result.to_dict()], "path": str(result.path), "day": window.label, "days": days},
            title="export",
        )
