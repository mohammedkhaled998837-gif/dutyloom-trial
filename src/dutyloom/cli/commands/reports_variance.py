"""``dutyloom report amendment-variance``: what each amendment did to the money, and why.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit, require_trader
from dutyloom.clock import parse_bound
from dutyloom.domain.validation import require_code
from dutyloom.reports import amendment_variance


def register_report_variance(group: click.Group) -> None:
    """Add the amendment-variance report to the reports group."""

    @group.command("amendment-variance")
    @click.option("--trader", "trader_code", default=None)
    @click.option("--since", "since_text", default=None, help="Amended on or after this instant.")
    @click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
    @click.option("--limit", type=int, default=2000, show_default=True, help="How many files to read.")
    @click.option("--top", type=int, default=20, show_default=True, help="How many to list.")
    @click.pass_context
    def report_amendment_variance(
        ctx: click.Context,
        trader_code: str | None,
        since_text: str | None,
        until_text: str | None,
        limit: int,
        top: int,
    ) -> int:
        """The money each amendment moved, per reason and per trader."""
        limit = require_limit(limit)
        if top < 0:
            raise click.BadParameter("cannot be negative", param_hint="--top")
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            report = amendment_variance.build(
                repos,
                since=parse_bound(since_text, repos.session.timezone) if since_text else None,
                until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
                trader_id=trader_id,
                limit=limit,
            )
        return emit_payload(ctx, report.to_dict(top=top), title="amendment variance")


__all__ = ["register_report_variance"]
