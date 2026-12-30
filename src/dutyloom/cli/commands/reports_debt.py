"""Reports about how debts are paid, abandoned or argued about.

Split from ``reports_ledger`` once that module reached the size where a command family
stops fitting in one sitting. These three read the same money from three angles: how long a
trader takes to pay (punctuality), what was given up on (write-offs), and the words typed
when it was given up on. They share the month window and the trader lookup, so they live
together.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit, require_trader
from dutyloom.clock import parse_bound
from dutyloom.reports import (
    cover,
    deferral_aging,
    leaderboard,
    plans,
    punctuality,
    refund_gaps,
    scorecard,
    waivers,
    write_offs,
)
from dutyloom.reports.month_close import MonthWindow


@reports_group.command("write-offs")
@click.option("--month", "month_text", required=True, help="The month to read, as YYYY-MM.")
@click.option("--trader", "trader_code", default=None)
@click.option(
    "--by-reason",
    is_flag=True,
    help="Add the abandoned money up per stated reason instead of per trader.",
)
@click.option("--reason", "reason_text", default=None, help="Only this stated reason.")
@click.pass_context
def report_write_offs(
    ctx: click.Context,
    month_text: str,
    trader_code: str | None,
    by_reason: bool,
    reason_text: str | None,
) -> int:
    """Balances abandoned this month, and money that came back for older ones."""
    app = app_of(ctx)
    window = MonthWindow.parse(month_text, tz=app.settings.tz())
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = write_offs.build(repos, window, trader_id=trader_id, reason=reason_text)
    payload = report.to_dict()
    payload["reason"] = reason_text
    payload["rows"] = [line.to_dict() for line in (report.reasons if by_reason else report.lines)]
    payload["grouped_by"] = "reason" if by_reason else "trader"
    return emit_payload(ctx, payload, title="write-offs")


@reports_group.command("punctuality")
@click.option("--since", "since_text", default=None, help="Charges raised on or after this instant.")
@click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_punctuality(ctx: click.Context, since_text: str | None, until_text: str | None) -> int:
    """How long each trader takes to pay a charge, slowest first."""
    app = app_of(ctx)
    with app.read() as repos:
        report = punctuality.build(
            repos,
            since=parse_bound(since_text, repos.session.timezone) if since_text else None,
            until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
        )
    return emit_payload(ctx, report.to_dict(), title="payment punctuality")


@reports_group.command("plans-by-trader")
@click.option("--trader", "trader_code", default=None, help="Only this trader's plans.")
@click.pass_context
def report_plans_by_trader(ctx: click.Context, trader_code: str | None) -> int:
    """Payment plans folded per trader, the one furthest behind first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = plans.build(repos, trader_id=trader_id)
    return emit_payload(
        ctx,
        {
            "as_of": report.as_of.isoformat(),
            "rows": [row.to_dict() for row in report.by_trader],
            "outstanding": report.outstanding.format(symbol="$"),
            "overdue_amount": report.overdue_amount.format(symbol="$"),
        },
        title="plans by trader",
    )


@reports_group.command("scorecard")
@click.option("--trader", "trader_code", default=None, help="Only this trader.")
@click.option("--limit", type=int, default=100, show_default=True, help="How many traders to list.")
@click.pass_context
def report_scorecard(ctx: click.Context, trader_code: str | None, limit: int) -> int:
    """One page per trader: lodged, owed, argued about, paid and written off."""
    limit = require_limit(limit)
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = scorecard.build(repos, trader_id=trader_id, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="trader scorecard")


@reports_group.command("cover")
@click.option("--trader", "trader_code", default=None, help="Only this trader.")
@click.option("--limit", type=int, default=100, show_default=True, help="How many traders to list.")
@click.pass_context
def report_cover(ctx: click.Context, trader_code: str | None, limit: int) -> int:
    """What is owed beyond what the active bonds could still answer for."""
    limit = require_limit(limit)
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        report = cover.build(repos, trader_id=trader_id, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="bond cover")


@reports_group.command("waivers")
@click.option("--trader", "trader_code", default=None, help="Only this trader's waivers.")
@click.option(
    "--by-trader",
    is_flag=True,
    help="Add the decisions up per trader instead of listing each one.",
)
@click.option("--by-reason", is_flag=True, help="Add them up per stated ground instead.")
@click.option("--by-authority", is_flag=True, help="Add them up per actor who granted them.")
@click.option("--by-month", is_flag=True, help="Add them up per month they were granted in.")
@click.pass_context
def report_waivers(
    ctx: click.Context,
    trader_code: str | None,
    by_trader: bool,
    by_reason: bool,
    by_authority: bool,
    by_month: bool,
) -> int:
    """Every interest waiver, standing or lapsed, with the money it holds back."""
    if sum((by_trader, by_reason, by_authority, by_month)) > 1:
        raise click.BadParameter(
            "pick one grouping: --by-trader, --by-reason, --by-authority or --by-month",
            param_hint="--by-trader",
        )
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = require_trader(repos, trader_code).id if trader_code else None
        # cap:ok waivers.build takes no page: every waiver in the book is folded
        report = waivers.build(repos, trader_id=trader_id)
    payload = report.to_dict()
    if by_trader:
        payload["rows"] = payload.pop("traders")
        payload["grouped_by"] = "trader"
    elif by_reason:
        payload["rows"] = payload.pop("reasons")
        payload["grouped_by"] = "reason"
    elif by_authority:
        payload["rows"] = payload.pop("authorities")
        payload["grouped_by"] = "authority"
    elif by_month:
        payload["rows"] = payload.pop("months")
        payload["grouped_by"] = "month"
    else:
        payload["grouped_by"] = "waiver"
    return emit_payload(ctx, payload, title="interest waivers")


@reports_group.command("refund-gaps")
@click.option("--limit", type=int, default=200, show_default=True)
@click.option("--all-traders", is_flag=True, help="Include the traders with nothing unclaimed.")
@click.pass_context
def report_refund_gaps(ctx: click.Context, limit: int, all_traders: bool) -> int:
    """Money traders have on account that nobody has claimed back."""
    app = app_of(ctx)
    with app.read() as repos:
        report = refund_gaps.build(repos, limit=limit, only_with_gap=not all_traders)
    return emit_payload(ctx, report.to_dict(), title="refund gaps")


@reports_group.command("deferral-aging")
@click.option("--limit", type=int, default=500, show_default=True)
@click.pass_context
def report_deferral_aging(ctx: click.Context, limit: int) -> int:
    """Bond draws still held, by how long they have been held."""
    app = app_of(ctx)
    with app.read() as repos:
        report = deferral_aging.build(repos, limit=limit)
    return emit_payload(ctx, report.to_dict(), title="deferral aging")


@reports_group.command("top-traders")
@click.option(
    "--by",
    "ranking",
    type=click.Choice(list(leaderboard.RANKINGS)),
    default=leaderboard.BY_DUTY,
    show_default=True,
    help="Which number to rank by.",
)
@click.option(
    "--limit",
    type=int,
    default=leaderboard.DEFAULT_LIMIT,
    show_default=True,
    help="How many traders to keep.",
)
@click.option("--since", "since_text", default=None, help="Created on or after this instant.")
@click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
@click.pass_context
def report_top_traders(
    ctx: click.Context,
    ranking: str,
    limit: int,
    since_text: str | None,
    until_text: str | None,
) -> int:
    """The traders ranked by duty, by what they owe, or by how many files they lodged."""
    limit = require_limit(limit)
    app = app_of(ctx)
    with app.read() as repos:
        report = leaderboard.build(
            repos,
            ranking=ranking,
            limit=limit,
            since=parse_bound(since_text, repos.session.timezone) if since_text else None,
            until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
        )
    return emit_payload(ctx, report.to_dict(), title="top traders")
