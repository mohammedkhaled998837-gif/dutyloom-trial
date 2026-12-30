"""``dutyloom report`` commands about money moving through a period.

Split from the reports that read a balance at a point in time (credit, exposure, trial
balance, bad debt, write-offs, recoveries, forecast, plans, drawback, refunds): these four
answer "what crossed the account this month" - close, cash, collections by method, and the
interest a month added.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import app_of, emit_payload, require_trader
from dutyloom.reports import (
    cash,
    digest,
    dwell,
    instalment_calendar,
    interest,
    methods,
    month_close,
)
from dutyloom.reports.month_close import MonthWindow


@reports_group.command("month-close")
@click.option("--month", "month_text", required=True, help="The month to close, as YYYY-MM.")
@click.option("--trader", "trader_code", default=None)
@click.pass_context
def report_month_close(ctx: click.Context, month_text: str, trader_code: str | None) -> int:
    """Opening, first charges, signed amendments, voids, cash movements and closing."""
    app = app_of(ctx)
    window = MonthWindow.parse(month_text, tz=app.settings.tz())
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, trader_code).id
        report = month_close.build(repos, window, trader_id=trader_id)
    return emit_payload(ctx, {"rows": [report.to_dict()], **report.to_dict()}, title="month close")


@reports_group.command("interest")
@click.option("--month", "month_text", required=True, help="The month to read, as YYYY-MM.")
@click.option("--trader", "trader_code", default=None)
@click.option(
    "--ignore-decisions",
    is_flag=True,
    help="Show the interest a waiver or an open dispute is holding back.",
)
@click.option("--by-customer", is_flag=True, help="Add up per trader instead of per declaration.")
@click.pass_context
def report_interest(
    ctx: click.Context,
    month_text: str,
    trader_code: str | None,
    ignore_decisions: bool,
    by_customer: bool,
) -> int:
    """What one month added to the late interest on every unpaid balance."""
    app = app_of(ctx)
    window = MonthWindow.parse(month_text, tz=app.settings.tz())
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = interest.build(repos, window, trader_id=trader_id, respect_waiver=not ignore_decisions)
    payload = report.to_dict()
    if by_customer:
        payload["rows"] = payload.pop("customers")
    return emit_payload(ctx, payload, title="interest")


@reports_group.command("collections")
@click.option("--month", "month_text", required=True, help="The month to read, as YYYY-MM.")
@click.option("--trader", "trader_code", default=None)
@click.option(
    "--by-trader",
    is_flag=True,
    help="Show who paid instead of how they paid.",
)
@click.option(
    "--reversed-only",
    is_flag=True,
    help="Only the methods, or traders, that had money taken back.",
)
@click.pass_context
def report_collections(
    ctx: click.Context,
    month_text: str,
    trader_code: str | None,
    by_trader: bool,
    reversed_only: bool,
) -> int:
    """Money received in one month, split by how it arrived, with reversals taken out."""
    app = app_of(ctx)
    window = MonthWindow.parse(month_text, tz=app.settings.tz())
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = methods.build(repos, window, trader_id=trader_id, reversed_only=reversed_only)
    payload = report.to_dict()
    payload["grouped_by"] = "trader" if by_trader else "method"
    if by_trader:
        payload["rows"] = payload.pop("traders")
    return emit_payload(ctx, payload, title="collections")


@reports_group.command("cash")
@click.option("--month", "month_text", required=True, help="The month to read, as YYYY-MM.")
@click.option("--trader", "trader_code", default=None)
@click.pass_context
def report_cash(ctx: click.Context, month_text: str, trader_code: str | None) -> int:
    """Monthly net cash. has_returns flags any reversals or paid refunds."""
    app = app_of(ctx)
    window = MonthWindow.parse(month_text, tz=app.settings.tz())
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, trader_code).id
        report = cash.build(repos, window, trader_id=trader_id)
    return emit_payload(ctx, {"rows": [report.to_dict()], **report.to_dict()}, title="cash")


__all__ = ["register_flow_reports"]


def register_flow_reports() -> None:
    """The commands register themselves on import through the decorator."""


@reports_group.command("instalment-calendar")
@click.option("--months", type=click.IntRange(min=1), default=6, show_default=True)
@click.pass_context
def report_instalment_calendar(ctx: click.Context, months: int) -> int:
    """What the payment plans will collect, month by month, and what is already late."""
    app = app_of(ctx)
    with app.read() as repos:
        report = instalment_calendar.build(repos, months=months)
    return emit_payload(ctx, report.to_dict(), title="instalment calendar")


@reports_group.command("dwell")
@click.option("--limit", type=int, default=200, show_default=True)
@click.pass_context
def report_dwell(ctx: click.Context, limit: int) -> int:
    """How long goods sat between arriving and clearing, and what is still waiting."""
    with app_of(ctx).read() as repos:
        report = dwell.build(repos, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="dwell")


@reports_group.command("digest")
@click.option("--month", "month_text", required=True, help="The month to read, as YYYY-MM.")
@click.pass_context
def report_digest(ctx: click.Context, month_text: str) -> int:
    """First charges, correction differences, voids and balances for one month."""
    app = app_of(ctx)
    window = MonthWindow.parse(month_text, tz=app.settings.tz())
    with app.read() as repos:
        report = digest.build(repos, window)
    return emit_payload(ctx, {"rows": [report.to_dict()], **report.to_dict()}, title="month digest")
