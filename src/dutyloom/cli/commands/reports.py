"""``dutyloom report`` commands."""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_trader
from dutyloom.clock import parse_bound
from dutyloom.errors import ExitCode
from dutyloom.money import Money
from dutyloom.reports import (
    aging,
    aging_by_trader,
    drift,
    exceptions,
    release_plan,
    shipment_cost,
)
from dutyloom.reports import statement as statement_report


@click.group(name="report")
def reports_group() -> None:
    """Duty, revenue, quota, aging and exception reports."""


@reports_group.command("aging")
@click.option("--trader", "trader_code", default=None)
@click.option(
    "--include-abandoned",
    is_flag=True,
    help="Also list declarations written off in full, with nothing outstanding.",
)
@click.option("--waived-only", is_flag=True, help="Only balances whose interest was waived.")
@click.option("--disputed-only", is_flag=True, help="Only balances under an open dispute.")
@click.option(
    "--min-days",
    type=int,
    default=0,
    show_default=True,
    help="Only list balances at least this many days old.",
)
@click.pass_context
def report_aging(
    ctx: click.Context,
    trader_code: str | None,
    include_abandoned: bool,
    waived_only: bool,
    disputed_only: bool,
    min_days: int,
) -> int:
    """Outstanding duty by age."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, trader_code).id
        report = aging.build(
            repos,
            trader_id=trader_id,
            include_abandoned=include_abandoned,
            waived_only=waived_only,
            disputed_only=disputed_only,
            min_days=min_days,
        )
    return emit_payload(ctx, report.to_dict(), title="aging")


@reports_group.command("aging-by-trader")
@click.option("--trader", "trader_code", default=None)
@click.pass_context
def report_aging_by_trader(ctx: click.Context, trader_code: str | None) -> int:
    """Which client owes how much, and for how long."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        matrix = aging_by_trader.build(repos, trader_id=trader_id)
    payload = matrix.to_dict()
    payload["rows"] = [row.to_dict() for row in matrix.rows]
    return emit_payload(ctx, payload, title="aging by trader")


@reports_group.command("statement")
@click.option("--trader", "trader_code", required=True)
@click.option("--since", default=None, help="ISO-8601 instant; earlier movements become the opening balance.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_statement(ctx: click.Context, trader_code: str, since: str | None, until: str | None) -> int:
    """A trader's charges and receipts with a running balance."""
    app = app_of(ctx)
    with app.read() as repos:
        trader = require_trader(repos, trader_code)
        statement = statement_report.build(
            repos,
            trader.id,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
        )
    return emit_payload(ctx, statement.to_dict(), title="statement of account")


@reports_group.command("exceptions")
@click.option(
    "--min-interest",
    default=None,
    help="Only report late interest at or above this amount, e.g. 25.00.",
)
@click.option("--by-kind", is_flag=True, help="Fold the list into one row per kind.")
@click.option("--by-trader", is_flag=True, help="Fold the list into one row per trader.")
@click.pass_context
def report_exceptions(ctx: click.Context, min_interest: str | None, by_kind: bool, by_trader: bool) -> int:
    """Everything that needs a human today."""
    app = app_of(ctx)
    floor = Money.parse(min_interest) if min_interest else None
    with app.read() as repos:
        report = exceptions.build(repos, min_interest=floor)
    if by_kind and by_trader:
        raise click.BadParameter("pick one grouping: --by-kind or --by-trader", param_hint="--by-kind")
    payload = report.to_dict()
    payload["rows"] = payload.pop("items")
    if by_kind:
        payload["grouped_by"] = "kind"
        payload["rows"] = report.by_kind
    elif by_trader:
        payload["grouped_by"] = "trader"
        payload["rows"] = payload.pop("traders")
    else:
        payload["grouped_by"] = "item"
    return emit_payload(ctx, payload, title="exceptions")


@reports_group.command("shipment-cost")
@click.option("--reference", required=True, help="Shipment reference, e.g. SHP-1.")
@click.pass_context
def report_shipment_cost(ctx: click.Context, reference: str) -> int:
    """What one shipment cost to clear, charges and declared costs in USD."""
    app = app_of(ctx)
    with app.read() as repos:
        report = shipment_cost.build(repos, reference)
    return emit_payload(ctx, report.to_dict(), title="shipment cost")


@reports_group.command("drift")
@click.option("--declaration", "number", required=True, help="Declaration number, e.g. DECL-1.")
@click.pass_context
def report_drift(ctx: click.Context, number: str) -> int:
    """Check whether an assessment still rests on today's schedule."""
    app = app_of(ctx)
    with app.read() as repos:
        report = drift.build(repos, number)
    status = emit_payload(ctx, report.to_dict(), title="drift")
    return status if report.clean else int(ExitCode.PARTIAL)


from dutyloom.cli.commands.reports_day import register_report_day  # noqa: E402

register_report_day(reports_group)

from dutyloom.cli.commands.reports_documents import register_report_documents  # noqa: E402

register_report_documents(reports_group)

from dutyloom.cli.commands.reports_merge import register_report_merge  # noqa: E402

register_report_merge(reports_group)

from dutyloom.cli.commands.reports_lodgement import register_report_lodgement  # noqa: E402

register_report_lodgement(reports_group)

from dutyloom.cli.commands.reports_cycle import register_report_cycle  # noqa: E402

register_report_cycle(reports_group)

from dutyloom.cli.commands.reports_quota_need import register_report_quota_need  # noqa: E402

register_report_quota_need(reports_group)

from dutyloom.cli.commands.reports_variance import register_report_variance  # noqa: E402

register_report_variance(reports_group)

from dutyloom.cli.commands.reports_price_check import register_report_price_check  # noqa: E402

register_report_price_check(reports_group)

from dutyloom.cli.commands.reports_classification import register_report_classification  # noqa: E402

register_report_classification(reports_group)

from dutyloom.cli.commands.reports_origin_check import register_report_origin_check  # noqa: E402

register_report_origin_check(reports_group)

from dutyloom.cli.commands.reports_compliance import register_report_compliance  # noqa: E402

register_report_compliance(reports_group)

from dutyloom.cli.commands.reports_certificates import register_report_certificates  # noqa: E402

register_report_certificates(reports_group)

from dutyloom.cli.commands.reports_inspections import register_report_inspections  # noqa: E402

register_report_inspections(reports_group)

from dutyloom.cli.commands.reports_workload import register_report_workload  # noqa: E402

register_report_workload(reports_group)

from dutyloom.cli.commands.reports_compare import register_report_compare  # noqa: E402

register_report_compare(reports_group)


@reports_group.command("release-plan")
@click.option("--shipment", "reference", required=True, help="Shipment reference, e.g. SHP-1.")
@click.pass_context
def report_release_plan(ctx: click.Context, reference: str) -> int:
    """Which declarations on a shipment can be released now, and what is still owed."""
    app = app_of(ctx)
    with app.read() as repos:
        plan = release_plan.build(repos, reference)
    status = emit_payload(ctx, plan.to_dict(), title="release plan")
    return status if plan.cleared else int(ExitCode.PARTIAL)


import dutyloom.cli.commands.reports_balance  # noqa: E402,F401
