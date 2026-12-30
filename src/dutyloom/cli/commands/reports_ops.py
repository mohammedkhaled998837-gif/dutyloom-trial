"""Reports about the work itself: what is held, stuck, voided, amended or still open.

These read the declaration tables and answer "what has to be done next", which is a
different question from the ledger's own money reports in ``reports_ledger`` - close,
cash, credit, exposure, abandonment. They share only the ``report`` group and the
payload helper; splitting them keeps each module small enough to read in one sitting.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_trader
from dutyloom.clock import parse_bound
from dutyloom.reports import (
    actions,
    capacity,
    clearance,
    dispute_outcomes,
    disputes,
    dormancy,
    holds,
    pipeline,
    reasons,
    volume,
)


@reports_group.command("reason-index")
@click.option("--since", "since_text", default=None, help="Only reasons dated on or after this instant.")
@click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_reason_index(ctx: click.Context, since_text: str | None, until_text: str | None) -> int:
    """Every reason the ledger writes down, from all four tables, most repeated first."""
    app = app_of(ctx)
    with app.read() as repos:
        report = reasons.build(
            repos,
            since=parse_bound(since_text, repos.session.timezone) if since_text else None,
            until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
        )
    return emit_payload(ctx, report.to_dict(), title="reason index")


@reports_group.command("dispute-outcomes")
@click.option("--since", "since_text", default=None, help="Settled on or after this instant.")
@click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_dispute_outcomes(ctx: click.Context, since_text: str | None, until_text: str | None) -> int:
    """How the closed arguments ended, and how long each kind took."""
    app = app_of(ctx)
    with app.read() as repos:
        report = dispute_outcomes.build(
            repos,
            since=parse_bound(since_text, repos.session.timezone) if since_text else None,
            until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
        )
    return emit_payload(ctx, report.to_dict(), title="dispute outcomes")


@reports_group.command("dormant-traders")
@click.option("--days", type=click.IntRange(min=1), default=dormancy.DORMANT_DAYS, show_default=True)
@click.option("--limit", type=int, default=200, show_default=True)
@click.pass_context
def report_dormant_traders(ctx: click.Context, days: int, limit: int) -> int:
    """Accounts that stopped lodging, and what they still hold here."""
    app = app_of(ctx)
    with app.read() as repos:
        report = dormancy.build(repos, days=days, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="dormant traders")


@reports_group.command("capacity")
@click.option("--trader", "trader_code", default=None, help="Only this trader's bonds and licences.")
@click.pass_context
def report_capacity(ctx: click.Context, trader_code: str | None) -> int:
    """Bond headroom, open quotas and licence cover, and whether lodging is possible."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = capacity.build(repos, trader_id=trader_id, trader_code=trader_code)
    return emit_payload(ctx, report.to_dict(), title="lodging capacity")


@reports_group.command("volume")
@click.option(
    "--months",
    type=int,
    default=volume.DEFAULT_MONTHS,
    show_default=True,
    help="How many recent months to show.",
)
@click.option("--trader", "trader_code", default=None, help="Only this trader's declarations.")
@click.option("--by-trader", is_flag=True, help="Fold the work per trader instead of per month.")
@click.pass_context
def report_volume(ctx: click.Context, months: int, trader_code: str | None, by_trader: bool) -> int:
    """Declarations created, lodged, released and voided, month by month."""
    if months < 1:
        raise click.BadParameter("months has to be at least 1", param_hint="--months")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = volume.build(repos, months=months, trader_id=trader_id)
    payload = report.to_dict()
    payload["grouped_by"] = "trader" if by_trader else "month"
    if by_trader:
        payload["rows"] = payload.pop("traders")
    else:
        payload["rows"] = [month.to_dict() for month in report.months]
    return emit_payload(ctx, payload, title="volume")


@reports_group.command("actions")
@click.option("--blocking-only", is_flag=True, help="Hide routine and due-soon work.")
@click.option("--by-kind", is_flag=True, help="Fold the list into one row per kind of work.")
@click.pass_context
def report_actions(ctx: click.Context, blocking_only: bool, by_kind: bool) -> int:
    """One list of everything waiting, most urgent first."""
    app = app_of(ctx)
    with app.read() as repos:
        # cap:ok actions.build takes no page: every open item is read
        report = actions.build(repos)
    if by_kind:
        return emit_payload(
            ctx,
            {"as_of": report.as_of.isoformat(), "kinds": report.by_kind, "count": len(report.rows)},
            title="open work by kind",
        )
    rows = report.blocking if blocking_only else report.rows
    payload = report.to_dict()
    payload["count"] = len(rows)
    payload["rows"] = [row.to_dict() for row in rows]
    return emit_payload(ctx, payload, title="open work")


@reports_group.command("holds")
@click.option(
    "--by-reason",
    is_flag=True,
    help="Add the held goods up per stated reason instead of listing each declaration.",
)
@click.option(
    "--by-trader",
    is_flag=True,
    help="Add the held goods up per trader instead of listing each declaration.",
)
@click.pass_context
def report_holds(ctx: click.Context, by_reason: bool, by_trader: bool) -> int:
    """Every declaration held for inspection, the longest-held first."""
    app = app_of(ctx)
    with app.read() as repos:
        report = holds.build(repos)
    payload = report.to_dict()
    if by_reason and by_trader:
        raise click.BadParameter("pick one grouping: --by-reason or --by-trader", param_hint="--by-reason")
    if by_reason:
        payload["grouped_by"] = "reason"
        payload["rows"] = [row.to_dict() for row in report.reasons]
    elif by_trader:
        payload["grouped_by"] = "trader"
        payload["rows"] = [row.to_dict() for row in report.traders]
    else:
        payload["grouped_by"] = "declaration"
        payload["rows"] = [row.to_dict() for row in report.lines]
    return emit_payload(ctx, payload, title="holds")


@reports_group.command("clearance")
@click.option("--trader", "trader_code", default=None, help="Only this trader's declarations.")
@click.option(
    "--slowest",
    type=int,
    default=clearance.SLOWEST_LIMIT,
    show_default=True,
    help="How many of the slowest clearances to list.",
)
@click.option("--by-port", is_flag=True, help="Fold the clearances per port instead.")
@click.pass_context
def report_clearance(ctx: click.Context, trader_code: str | None, slowest: int, by_port: bool) -> int:
    """Days from lodgement to release, the slowest first, and the month-by-month shape."""
    if slowest < 1:
        raise click.BadParameter("slowest has to be at least 1", param_hint="--slowest")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = clearance.build(repos, trader_id=trader_id, slowest=slowest)
    payload = report.to_dict()
    payload["grouped_by"] = "port" if by_port else "declaration"
    if by_port:
        payload["rows"] = payload.pop("ports")
    return emit_payload(ctx, payload, title="clearance")


@reports_group.command("pipeline")
@click.option("--trader", "trader_code", default=None, help="Only this trader's declarations.")
@click.option(
    "--by-trader",
    is_flag=True,
    help="Fold the open files per trader instead of by stage.",
)
@click.option(
    "--stuck-days",
    type=int,
    default=pipeline.STUCK_DAYS,
    show_default=True,
    help="How many days without a state change counts as stuck.",
)
@click.pass_context
def report_pipeline(ctx: click.Context, trader_code: str | None, by_trader: bool, stuck_days: int) -> int:
    """Open declarations by stage, with the money parked in each and the files that stopped moving."""
    if stuck_days < 1:
        raise click.BadParameter("stuck-days has to be at least 1", param_hint="--stuck-days")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = pipeline.build(repos, trader_id=trader_id, stuck_days=stuck_days)
    payload = report.to_dict()
    payload["grouped_by"] = "trader" if by_trader else "stage"
    if by_trader:
        payload["rows"] = payload.pop("traders")
    return emit_payload(ctx, payload, title="pipeline")


@reports_group.command("disputes")
@click.pass_context
def report_disputes(ctx: click.Context) -> int:
    """Every charge the client is arguing about, and how long it has run."""
    app = app_of(ctx)
    with app.read() as repos:
        report = disputes.build(repos)
    payload = report.to_dict()
    payload["rows"] = [line.to_dict() for line in report.lines]
    return emit_payload(ctx, payload, title="disputes")


__all__ = ["register_ops_reports"]


def register_ops_reports() -> None:
    """The commands register themselves on import through the decorator."""
