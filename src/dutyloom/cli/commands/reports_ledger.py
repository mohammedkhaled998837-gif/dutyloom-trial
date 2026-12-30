"""Reports about the ledger's own money: close, cash, credit, exposure, abandonment.

Split from the reports that answer questions about the declarations themselves - duty by
heading, by rule, statements, exceptions - because the two sets read different tables for
different reasons. Operational reports (holds, pipeline, clearance, voids, amendments,
capacity, disputes, actions) are about what has to be done next, and live in ``reports_ops``.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_trader
from dutyloom.clock import parse_bound
from dutyloom.money import Money
from dutyloom.reports import (
    bad_debt,
    credit,
    drawback,
    exposure,
    forecast,
    plans,
    recoveries,
    refunds,
    trial_balance,
)
from dutyloom.reports import statement as statement_report
from dutyloom.reports.month_close import MonthWindow
from dutyloom.spec.enums import DrawbackState

DRAWBACK_STATES = [state.value for state in DrawbackState]


@reports_group.command("forecast")
@click.option("--weeks", type=int, default=forecast.DEFAULT_WEEKS, show_default=True)
@click.option("--trader", "trader_code", default=None, help="Only this trader's undated balance.")
@click.pass_context
def report_forecast(ctx: click.Context, weeks: int, trader_code: str | None) -> int:
    """Expected duty collection, week by week."""
    if weeks < 1:
        raise click.BadParameter("weeks has to be at least 1", param_hint="--weeks")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = forecast.build(repos, weeks=weeks, trader_id=trader_id)
    return emit_payload(ctx, report.to_dict(), title="collection forecast")


@reports_group.command("refunds")
@click.option("--trader", "trader_code", default=None, help="Only this trader's claims.")
@click.option(
    "--by-reason",
    is_flag=True,
    help="List the claims folded by the reason the overpayment was explained with.",
)
@click.option(
    "--by-refusal",
    is_flag=True,
    help="List the refused claims folded by the note the decision was written with.",
)
@click.option("--by-trader", is_flag=True, help="Fold the claims per trader instead.")
@click.pass_context
def report_refunds(
    ctx: click.Context,
    trader_code: str | None,
    by_reason: bool,
    by_refusal: bool,
    by_trader: bool,
) -> int:
    """Refund claims by state, with the money asked for, refused, waiting and paid."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = refunds.build(repos, trader_id=trader_id)  # cap:ok build reads every claim
    payload = report.to_dict()
    if sum((by_reason, by_refusal, by_trader)) > 1:
        raise click.BadParameter(
            "pick one grouping: --by-reason, --by-refusal or --by-trader", param_hint="--by-reason"
        )
    if by_trader:
        payload["grouped_by"] = "trader"
        payload["rows"] = payload.pop("traders")
    elif by_refusal:
        payload["grouped_by"] = "refusal"
        payload["rows"] = [bucket.to_dict() for bucket in report.refusals]
    elif by_reason:
        payload["grouped_by"] = "reason"
        payload["rows"] = [bucket.to_dict() for bucket in report.reasons]
    else:
        payload["grouped_by"] = "state"
    return emit_payload(ctx, payload, title="refunds")


@reports_group.command("recoveries")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--by-trader", is_flag=True, help="Fold the recoveries per trader.")
@click.pass_context
def report_recoveries(ctx: click.Context, since: str | None, until: str | None, by_trader: bool) -> int:
    """Every recovery of a written-off debt, one per line."""
    app = app_of(ctx)
    with app.read() as repos:
        report = recoveries.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
        )
    payload = report.to_dict()
    payload["grouped_by"] = "trader" if by_trader else "recovery"
    if by_trader:
        payload["rows"] = payload.pop("traders")
    else:
        payload["rows"] = [line.to_dict() for line in report.lines]
    return emit_payload(ctx, payload, title="recoveries")


@reports_group.command("trial-balance")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_trial_balance(ctx: click.Context, since: str | None, until: str | None) -> int:
    """Opening, first charges, amendment differences, voids, cash movements and closing."""
    app = app_of(ctx)
    with app.read() as repos:
        report = trial_balance.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
        )
    return emit_payload(ctx, report.to_dict(), title="trial balance")


@reports_group.command("bad-debt")
@click.option("--month", "month_text", default=None, help="The month to end on, as YYYY-MM.")
@click.option("--months", type=int, default=6, show_default=True, help="How many months back.")
@click.pass_context
def report_bad_debt(ctx: click.Context, month_text: str | None, months: int) -> int:
    """What the ledger gave up on, month by month."""
    app = app_of(ctx)
    with app.read() as repos:
        window = (
            MonthWindow.parse(month_text, tz=app.settings.tz())
            if month_text
            else MonthWindow(repos.today().year, repos.today().month, tz=repos.session.timezone)
        )
        trend = bad_debt.build(repos, window, months=months)
    payload = trend.to_dict()
    payload["rows"] = [month.to_dict() for month in trend.months]
    return emit_payload(ctx, payload, title="bad debt")


@reports_group.command("credit")
@click.option("--trader", "trader_code", default=None)
@click.option("--min-days", type=int, default=0, show_default=True, help="Only money held this long.")
@click.pass_context
def report_credit(ctx: click.Context, trader_code: str | None, min_days: int) -> int:
    """Money held on account, and how long it has been there."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = credit.build(repos, trader_id=trader_id, min_days=min_days)
    payload = report.to_dict()
    payload["rows"] = [line.to_dict() for line in report.lines]
    return emit_payload(ctx, payload, title="credit held")


@reports_group.command("exposure")
@click.option("--trader", "trader_code", default=None)
@click.option("--min-interest", default=None, help="Only traders who owe at least this much interest.")
@click.pass_context
def report_exposure(ctx: click.Context, trader_code: str | None, min_interest: str | None) -> int:
    """What each trader owes, what was abandoned, and what is held on account."""
    app = app_of(ctx)
    floor = Money.parse(min_interest) if min_interest else None
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = exposure.build(repos, trader_id=trader_id, min_interest=floor)
    payload = report.to_dict()
    payload["rows"] = [line.to_dict() for line in report.lines]
    return emit_payload(ctx, payload, title="exposure")


@reports_group.command("statements")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_statements(ctx: click.Context, since: str | None, until: str | None) -> int:
    """One statement per trader with a balance, and the totals across the book."""
    app = app_of(ctx)
    with app.read() as repos:
        batch = statement_report.build_batch(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
        )
    return emit_payload(ctx, batch.to_dict(), title="statements")


@reports_group.command("plans")
@click.option("--trader", "trader_code", default=None, help="Only this trader's plans.")
@click.option("--overdue-only", is_flag=True, help="Only plans with a late instalment.")
@click.pass_context
def report_plans(ctx: click.Context, trader_code: str | None, overdue_only: bool) -> int:
    """Every payment plan still owing money, the most overdue instalments first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = plans.build(repos, trader_id=trader_id, overdue_only=overdue_only)
    return emit_payload(ctx, report.to_dict(), title="payment plans")


@reports_group.command("drawback")
@click.option("--trader", "trader_code", default=None, help="Only this trader's claims.")
@click.option("--state", type=click.Choice(DRAWBACK_STATES), default=None, help="Only this state.")
@click.option("--by-trader", is_flag=True, help="Fold the claims per trader instead of listing each one.")
@click.option("--closing-only", is_flag=True, help="Only claims inside the closing window.")
@click.option("--closing-days", type=click.IntRange(min=1), default=drawback.CLOSING_DAYS, show_default=True)
@click.pass_context
def report_drawback(
    ctx: click.Context,
    trader_code: str | None,
    state: str | None,
    by_trader: bool,
    closing_only: bool,
    closing_days: int,
) -> int:
    """Drawback claims by state, and the ones whose claim window is closing."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = drawback.build(
            repos,
            trader_id=trader_id,
            only_state=DrawbackState.parse(state, field="drawback state") if state else None,
            closing_only=closing_only,
            closing_days=closing_days,
        )
    payload = report.to_dict()
    payload["grouped_by"] = "trader" if by_trader else "claim"
    if by_trader:
        payload["rows"] = payload.pop("traders")
    return emit_payload(ctx, payload, title="drawback")


__all__ = ["register_ledger_reports"]


def register_ledger_reports() -> None:
    """The commands register themselves on import through the decorator."""
