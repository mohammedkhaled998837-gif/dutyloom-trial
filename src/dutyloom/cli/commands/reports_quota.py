"""``dutyloom report duty-by-quota``: what each tariff quota carried.

Kept out of the other report modules because it reads one thing: the quota an
assessed line claimed and the duty that line was charged.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload
from dutyloom.clock import parse_bound
from dutyloom.reports import duty_by_quota


@reports_group.command("duty-by-quota")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def report_duty_by_quota(ctx: click.Context, since: str | None, until: str | None, limit: int) -> int:
    """Duty cleared under each tariff quota, largest first."""
    app = app_of(ctx)
    with app.read() as repos:
        report = duty_by_quota.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
            limit=limit,
        )
    return emit_payload(ctx, report.to_dict(), title="duty by quota")


__all__ = ["report_duty_by_quota"]
