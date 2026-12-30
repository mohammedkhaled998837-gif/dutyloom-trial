"""``dutyloom report`` commands about what the duty is made of.

Split from the reports that answer questions about the ledger's own work (aging, statement,
exceptions, drift, shipment cost): these read the tariff and the assessments and answer
"where did this money come from" - by heading, by rule, by month, by declaration, by revenue
line, by quota, and at which exchange rate.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit, require_trader
from dutyloom.clock import parse_bound
from dutyloom.reports import (
    duty_by_declaration,
    duty_by_heading,
    duty_by_month,
    duty_by_origin,
    duty_by_rule,
    duty_by_trader,
    duty_matrix,
    fx_cover,
    heading_trend,
    quota_utilization,
    revenue,
)
from dutyloom.reports.month_close import MonthWindow


@reports_group.command("heading-trend")
@click.option("--heading", "heading_code", required=True, help="Tariff heading, e.g. 8471.30.")
@click.option("--month", "month_text", default=None, help="The month to end on, as YYYY-MM.")
@click.option(
    "--months",
    type=int,
    default=heading_trend.DEFAULT_MONTHS,
    show_default=True,
    help="How many months back to read.",
)
@click.pass_context
def report_heading_trend(ctx: click.Context, heading_code: str, month_text: str | None, months: int) -> int:
    """Net duty per month for one heading, including corrections and voids."""
    if months < 1:
        raise click.BadParameter("months has to be at least 1", param_hint="--months")
    app = app_of(ctx)
    with app.read() as repos:
        window = (
            MonthWindow.parse(month_text, tz=app.settings.tz())
            if month_text
            else MonthWindow(repos.today().year, repos.today().month, tz=repos.session.timezone)
        )
        report = heading_trend.build(repos, heading_code, window, months=months)
    return emit_payload(ctx, report.to_dict(), title="heading trend")


@reports_group.command("duty-by-trader")
@click.option("--since", "since_text", default=None, help="Assessed on or after this instant.")
@click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True, help="How many traders to list.")
@click.pass_context
def report_duty_by_trader(
    ctx: click.Context, since_text: str | None, until_text: str | None, limit: int
) -> int:
    """First charges, corrections, voids and balances per trader, largest debt first."""
    limit = require_limit(limit)
    app = app_of(ctx)
    with app.read() as repos:
        report = duty_by_trader.build(
            repos,
            since=parse_bound(since_text, repos.session.timezone) if since_text else None,
            until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
            limit=limit,
        )
    return emit_payload(ctx, report.to_dict(), title="duty by trader")


@reports_group.command("fx")
@click.option(
    "--stale-days",
    type=int,
    default=fx_cover.STALE_DAYS,
    show_default=True,
    help="How many days a rate can be in force before it counts as stale.",
)
@click.pass_context
def report_fx(ctx: click.Context, stale_days: int) -> int:
    """The rate in force for each currency, its age, and what depends on it."""
    if stale_days < 0:
        raise click.BadParameter("stale-days cannot be negative", param_hint="--stale-days")
    app = app_of(ctx)
    with app.read() as repos:
        report = fx_cover.build(repos, stale_days=stale_days)
    return emit_payload(ctx, report.to_dict(), title="fx cover")


@reports_group.command("duty-by-declaration")
@click.option(
    "--limit",
    type=int,
    default=duty_by_declaration.TOP_LIMIT,
    show_default=True,
    help="How many of the largest declarations to list.",
)
@click.option("--trader", "trader_code", default=None, help="Only this trader's declarations.")
@click.pass_context
def report_duty_by_declaration(ctx: click.Context, limit: int, trader_code: str | None) -> int:
    """The declarations carrying the most duty, with each one's share of the book."""
    if limit < 1:
        raise click.BadParameter("limit has to be at least 1", param_hint="--limit")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = duty_by_declaration.build(repos, trader_id=trader_id, limit=limit)
    payload = report.to_dict()
    payload["rows"] = [row.to_dict() for row in report.rows]
    return emit_payload(ctx, payload, title="duty by declaration")


@reports_group.command("duty-by-heading")
@click.option("--since", default=None, help="ISO-8601 instant; defaults to all time.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def report_duty_by_heading(ctx: click.Context, since: str | None, until: str | None, limit: int) -> int:
    """Net duty and value by heading, including corrections and voids."""
    app = app_of(ctx)
    with app.read() as repos:
        report = duty_by_heading.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
            limit=limit,
        )
    return emit_payload(ctx, report.to_dict(), title="duty by heading")


@reports_group.command("duty-matrix")
@click.option("--month", "month_text", default=None, help="The last month to show, as YYYY-MM.")
@click.option("--months", type=int, default=duty_matrix.DEFAULT_MONTHS, show_default=True)
@click.option("--headings", type=int, default=duty_matrix.DEFAULT_HEADINGS, show_default=True)
@click.pass_context
def report_duty_matrix(ctx: click.Context, month_text: str | None, months: int, headings: int) -> int:
    """Net duty per heading per month, including corrections and voids."""
    if months < 1:
        raise click.BadParameter("months has to be at least 1", param_hint="--months")
    if headings < 1:
        raise click.BadParameter("headings has to be at least 1", param_hint="--headings")
    app = app_of(ctx)
    with app.read() as repos:
        window = MonthWindow.parse(month_text, tz=app.settings.tz()) if month_text else None
        matrix = duty_matrix.build(repos, months=months, headings=headings, at=window)
    return emit_payload(ctx, matrix.to_dict(), title="duty matrix")


@reports_group.command("revenue")
@click.option("--limit", type=int, default=24, show_default=True)
@click.pass_context
def report_revenue(ctx: click.Context, limit: int) -> int:
    """Monthly net duty, tax and fees with first charges, corrections and voids."""
    app = app_of(ctx)
    with app.read() as repos:
        report = revenue.build(repos, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="revenue by month")


@reports_group.command("quota-utilization")
@click.option("--limit", type=int, default=100, show_default=True)
@click.option(
    "--closing-only",
    is_flag=True,
    help="Only the quotas that are exhausted or nearly used up.",
)
@click.pass_context
def report_quota_utilization(ctx: click.Context, limit: int, closing_only: bool) -> int:
    """How much of each quota has been used, and how long its period has left."""
    app = app_of(ctx)
    with app.read() as repos:
        report = quota_utilization.build(repos, limit=limit, closing_only=closing_only)
    return emit_payload(ctx, report.to_dict(), title="quota utilization")


@reports_group.command("duty-by-origin")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def report_duty_by_origin(ctx: click.Context, since: str | None, until: str | None, limit: int) -> int:
    """Duty and value by the country the goods came from."""
    app = app_of(ctx)
    with app.read() as repos:
        report = duty_by_origin.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
            limit=limit,
        )
    return emit_payload(ctx, report.to_dict(), title="duty by origin")


@reports_group.command("duty-by-month")
@click.option("--month", "month_text", default=None, help="The month to end on, as YYYY-MM.")
@click.option("--months", type=int, default=12, show_default=True, help="How many months back.")
@click.option("--trader", "trader_code", default=None)
@click.pass_context
def report_duty_by_month(
    ctx: click.Context, month_text: str | None, months: int, trader_code: str | None
) -> int:
    """First charges, amendment differences, voids and closing balances by month."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        window = (
            MonthWindow.parse(month_text, tz=app.settings.tz())
            if month_text
            else MonthWindow(repos.today().year, repos.today().month, tz=repos.session.timezone)
        )
        trend = duty_by_month.build(repos, window, months=months, trader_id=trader_id)
    payload = trend.to_dict()
    payload["rows"] = [month.to_dict() for month in trend.months]
    return emit_payload(ctx, payload, title="duty by month")


@reports_group.command("duty-by-rule")
@click.pass_context
def report_duty_by_rule(ctx: click.Context) -> int:
    """How much duty came from each rule: quota, preference, specific, exempt."""
    app = app_of(ctx)
    with app.read() as repos:
        report = duty_by_rule.build(repos)
    return emit_payload(ctx, report.to_dict(), title="duty by rule")


__all__ = ["register_duty_reports"]


def register_duty_reports() -> None:
    """The commands register themselves on import through the decorator."""
