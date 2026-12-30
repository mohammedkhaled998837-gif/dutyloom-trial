"""Reports about declarations that changed after they were first written.

An amendment and a void are the two ways a declaration stops meaning what it said: one
replaces the charge, the other removes it. Both are ordinary - a value corrected, a consignment
that never sailed - and both are where an auditor looks first, because they are the only paths
by which duty leaves the book or moves without a payment behind it.

Split from ``reports_ops`` when that module reached the size a reviewer stops holding in one
sitting; the operational reports there answer "what has to be done next" and these answer "what
changed, and why".
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import app_of, emit_payload, require_trader
from dutyloom.reports import amendments, voids


@reports_group.command("amendments")
@click.option("--trader", "trader_code", default=None, help="Only this trader's declarations.")
@click.option(
    "--biggest",
    type=int,
    default=amendments.BIGGEST_LIMIT,
    show_default=True,
    help="How many of the largest movements to list.",
)
@click.option(
    "--by-trader",
    is_flag=True,
    help="Fold the amendments per trader instead of listing each declaration.",
)
@click.option(
    "--by-reason",
    is_flag=True,
    help="Fold them by the reason typed when the amendment was opened.",
)
@click.pass_context
def report_amendments(
    ctx: click.Context,
    trader_code: str | None,
    biggest: int,
    by_trader: bool,
    by_reason: bool,
) -> int:
    """Declarations assessed more than once, with the first and current duty side by side."""
    if biggest < 1:
        raise click.BadParameter("biggest has to be at least 1", param_hint="--biggest")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = amendments.build(repos, trader_id=trader_id, biggest=biggest)
    payload = report.to_dict()
    if by_trader and by_reason:
        raise click.BadParameter("pick one grouping: --by-trader or --by-reason", param_hint="--by-trader")
    if by_trader:
        payload["grouped_by"] = "trader"
        payload["rows"] = payload.pop("traders")
    elif by_reason:
        payload["grouped_by"] = "reason"
        payload["rows"] = payload.pop("reasons")
    else:
        payload["grouped_by"] = "declaration"
    return emit_payload(ctx, payload, title="amendments")


@reports_group.command("voids")
@click.option("--trader", "trader_code", default=None, help="Only this trader's declarations.")
@click.option("--limit", type=int, default=None, help="Only this many voids, biggest charge first.")
@click.pass_context
def report_voids(ctx: click.Context, trader_code: str | None, limit: int | None) -> int:
    """Voided declarations with their reasons, and the duty that left the book with them."""
    if limit is not None and limit < 1:
        raise click.BadParameter("limit has to be at least 1", param_hint="--limit")
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = voids.build(repos, trader_id=trader_id, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="voids")
