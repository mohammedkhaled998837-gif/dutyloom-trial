"""``dutyloom report duty-by-licence``: what each import licence carried.

Kept out of the other report modules because it reads one thing: the licence on an
assessed line and the duty that line was charged.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload
from dutyloom.clock import parse_bound
from dutyloom.reports import duty_by_licence, licence_renewals


@reports_group.command("duty-by-licence")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def report_duty_by_licence(ctx: click.Context, since: str | None, until: str | None, limit: int) -> int:
    """Duty cleared under each import licence, largest first."""
    app = app_of(ctx)
    with app.read() as repos:
        report = duty_by_licence.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
            limit=limit,
        )
    return emit_payload(ctx, report.to_dict(), title="duty by licence")


__all__ = ["report_duty_by_licence"]


@reports_group.command("licence-renewals")
@click.option("--within-days", type=int, default=60, show_default=True, help="How far ahead to look.")
@click.pass_context
def report_licence_renewals(ctx: click.Context, within_days: int) -> int:
    """The evidence behind each licence renewal coming up: what it carried and what is left."""
    app = app_of(ctx)
    with app.read() as repos:
        report = licence_renewals.build(repos, within_days=within_days)
    return emit_payload(ctx, report.to_dict(), title="licence renewals")
