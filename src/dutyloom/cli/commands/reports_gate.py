"""``dutyloom report`` commands about the things that let goods move.

Bonds, licences and shipments are the three permissions and consignments a declaration depends
on: a bond covers the duty, a licence covers a restricted heading, a shipment is the goods
themselves. They are read together because an expired one of any of the three stops the same
thing at the same gate, and they were pushing the operational reports past the module limit.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit, require_trader
from dutyloom.clock import parse_bound
from dutyloom.reports import (
    bonds,
    deadlines,
    licence_gaps,
    licences,
    programs,
    quota_burn,
    shipments,
    transit,
)
from dutyloom.spec.enums import ShipmentStatus


def _expiring_days(value: int) -> int:
    """The look-ahead window both expiry reports take, refused once.

    Two reports read the same flag and each refused a negative window; a third would have copied
    it again. The window is a number of days before an expiry counts as expiring, so it is not
    negative.
    """
    if value < 0:
        raise click.BadParameter("expiring-days cannot be negative", param_hint="--expiring-days")
    return value


@reports_group.command("licences")
@click.option("--trader", "trader_code", default=None, help="Only this trader's licences.")
@click.option(
    "--expiring-days",
    type=int,
    default=licences.EXPIRING_DAYS,
    show_default=True,
    help="How many days before expiry counts as expiring.",
)
@click.pass_context
def report_licences(ctx: click.Context, trader_code: str | None, expiring_days: int) -> int:
    """Every licence with the days it has left, the ones about to lapse first."""
    expiring_days = _expiring_days(expiring_days)
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = licences.build(repos, trader_id=trader_id, expiring_days=expiring_days)
    return emit_payload(ctx, report.to_dict(), title="licences")


@reports_group.command("bonds")
@click.option("--trader", "trader_code", default=None, help="Only this trader's facilities.")
@click.option(
    "--expiring-days",
    type=int,
    default=bonds.EXPIRING_DAYS,
    show_default=True,
    help="How many days before expiry counts as expiring.",
)
@click.pass_context
def report_bonds(ctx: click.Context, trader_code: str | None, expiring_days: int) -> int:
    """Every bond, soonest expiry first, with what is drawn and what is left."""
    expiring_days = _expiring_days(expiring_days)
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = bonds.build(repos, trader_id=trader_id, expiring_days=expiring_days)
    return emit_payload(ctx, report.to_dict(), title="bonds")


@reports_group.command("shipments")
@click.option("--trader", "trader_code", default=None, help="Only this trader's consignments.")
@click.option(
    "--status",
    type=click.Choice([status.value for status in ShipmentStatus]),
    default=None,
    help="Only consignments in this status.",
)
@click.option(
    "--by-port",
    is_flag=True,
    help="Fold the consignments into one row per port instead of listing each one.",
)
@click.option(
    "--by-mode",
    is_flag=True,
    help="Fold the consignments into one row per transport mode instead.",
)
@click.option(
    "--by-trader",
    is_flag=True,
    help="Fold the consignments into one row per trader instead.",
)
@click.option(
    "--stuck-days",
    type=int,
    default=shipments.STUCK_DAYS,
    show_default=True,
    help="Days at the port with nothing lodged before it counts as stuck.",
)
@click.pass_context
def report_shipments(
    ctx: click.Context,
    trader_code: str | None,
    status: str | None,
    by_port: bool,
    by_mode: bool,
    by_trader: bool,
    stuck_days: int,
) -> int:
    """Consignments by status, with the ones nobody has lodged against first."""
    if stuck_days < 1:
        raise click.BadParameter("stuck-days has to be at least 1", param_hint="--stuck-days")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        # cap:ok shipments.build takes no page: every consignment is read
        report = shipments.build(
            repos,
            trader_id=trader_id,
            status=ShipmentStatus.parse(status, field="shipment status") if status else None,
            stuck_days=stuck_days,
        )
    payload = report.to_dict()
    if sum((by_port, by_mode, by_trader)) > 1:
        raise click.BadParameter(
            "pick one grouping: --by-port, --by-mode or --by-trader", param_hint="--by-port"
        )
    if by_trader:
        payload["grouped_by"] = "trader"
        payload["rows"] = [row.to_dict() for row in report.traders]
    elif by_port:
        payload["grouped_by"] = "port"
        payload["rows"] = [row.to_dict() for row in report.ports]
    elif by_mode:
        payload["grouped_by"] = "mode"
        payload["rows"] = [row.to_dict() for row in report.modes]
    else:
        payload["grouped_by"] = "shipment"
        payload["rows"] = [row.to_dict() for row in report.lines]
    return emit_payload(ctx, payload, title="shipments")


@reports_group.command("transit")
@click.option(
    "--closing-days",
    type=int,
    default=transit.CLOSING_DAYS,
    show_default=True,
    help="How many days before the deadline counts as closing.",
)
@click.pass_context
def report_transit(ctx: click.Context, closing_days: int) -> int:
    """Bonded movements still open, the ones closest to breaking first."""
    if closing_days < 0:
        raise click.BadParameter("closing-days cannot be negative", param_hint="--closing-days")
    app = app_of(ctx)
    with app.read() as repos:
        report = transit.build(repos, closing_days=closing_days)
    return emit_payload(ctx, report.to_dict(), title="bonded transit")


@reports_group.command("programs")
@click.option("--since", "since_text", default=None, help="Lodged on or after this instant.")
@click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True, help="How many programs to list.")
@click.pass_context
def report_programs(ctx: click.Context, since_text: str | None, until_text: str | None, limit: int) -> int:
    """Duty per preference program, the ones carrying the most first."""
    limit = require_limit(limit)
    app = app_of(ctx)
    with app.read() as repos:
        report = programs.build(
            repos,
            since=parse_bound(since_text, repos.session.timezone) if since_text else None,
            until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
            limit=limit,
        )
    return emit_payload(ctx, report.to_dict(), title="preference programs")


@reports_group.command("quota-burn")
@click.option("--limit", type=int, default=100, show_default=True)
@click.option(
    "--short-only",
    is_flag=True,
    help="Only the quotas that will not last their period.",
)
@click.pass_context
def report_quota_burn(ctx: click.Context, limit: int, short_only: bool) -> int:
    """How long each quota lasts at the rate it is being used."""
    app = app_of(ctx)
    with app.read() as repos:
        report = quota_burn.build(repos, limit=limit, short_only=short_only)
    return emit_payload(ctx, report.to_dict(), title="quota burn")


@reports_group.command("licence-gaps")
@click.option("--limit", type=int, default=500, show_default=True)
@click.pass_context
def report_licence_gaps(ctx: click.Context, limit: int) -> int:
    """Restricted headings a trader cannot lodge today, and why."""
    app = app_of(ctx)
    with app.read() as repos:
        report = licence_gaps.build(repos, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="licence gaps")


@reports_group.command("deadlines")
@click.option(
    "--days",
    type=int,
    default=deadlines.HORIZON_DAYS,
    show_default=True,
    help="How far ahead to look.",
)
@click.pass_context
def report_deadlines(ctx: click.Context, days: int) -> int:
    """Bonds, licences, quotas and bonded movements due inside the horizon, soonest first."""
    if days < 0:
        raise click.BadParameter("days cannot be negative", param_hint="--days")
    app = app_of(ctx)
    with app.read() as repos:
        report = deadlines.build(repos, horizon_days=days)
    return emit_payload(ctx, report.to_dict(), title="deadlines")


__all__ = ["register_gate_reports"]


def register_gate_reports() -> None:
    """The commands register themselves on import through the decorator."""
