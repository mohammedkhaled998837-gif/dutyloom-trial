"""``dutyloom report cycle-time``: how long a file waits, and whose wait it was.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_trader
from dutyloom.clock import parse_bound
from dutyloom.domain.validation import require_code
from dutyloom.reports import cycle_time


def register_report_cycle(group: click.Group) -> None:
    """Add the cycle-time report to the reports group."""

    @group.command("cycle-time")
    @click.option("--since", "since_text", default=None, help="Created on or after this instant.")
    @click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
    @click.option("--trader", "trader_code", default=None)
    @click.option("--slowest", type=int, default=10, show_default=True, help="How many files to name.")
    @click.option("--by-trader", is_flag=True, help="Fold the waits per trader instead.")
    @click.pass_context
    def report_cycle_time(
        ctx: click.Context,
        since_text: str | None,
        until_text: str | None,
        trader_code: str | None,
        slowest: int,
        by_trader: bool,
    ) -> int:
        """The wait from draft to lodgement, lodgement to release, and end to end."""
        if slowest < 0:
            raise click.BadParameter("cannot be negative", param_hint="--slowest")
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            # cap:ok cycle_time.build reads every declaration; `slowest` is the only cut
            report = cycle_time.build(
                repos,
                since=parse_bound(since_text, repos.session.timezone) if since_text else None,
                until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
                trader_id=trader_id,
                slowest=slowest,
            )
        payload = report.to_dict()
        if by_trader:
            # The stage view says how slow the book is; this says whose files are slow.
            payload = {
                "traders": payload["traders"],
                "count": len(report.traders),
                "slowest": payload["slowest"],
            }
        return emit_payload(ctx, payload, title="cycle time")


__all__ = ["register_report_cycle"]
