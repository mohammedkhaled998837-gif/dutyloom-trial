"""``dutyloom report actor-workload``: who did the work, and what kind of work it was.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit
from dutyloom.clock import parse_bound
from dutyloom.reports import actor_workload


def register_report_workload(group: click.Group) -> None:
    """Add the actor-workload report to the reports group."""

    @group.command("actor-workload")
    @click.option("--since", "since_text", default=None, help="Events on or after this instant.")
    @click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
    @click.option("--limit", type=int, default=20000, show_default=True, help="How many events to read.")
    @click.pass_context
    def report_actor_workload(
        ctx: click.Context, since_text: str | None, until_text: str | None, limit: int
    ) -> int:
        """Audited changes per actor, busiest first, with what moved."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            workload = actor_workload.build(
                repos,
                since=parse_bound(since_text, repos.session.timezone) if since_text else None,
                until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
                limit=limit,
            )
        return emit_payload(ctx, workload.to_dict(), title="actor workload")


__all__ = ["register_report_workload"]
