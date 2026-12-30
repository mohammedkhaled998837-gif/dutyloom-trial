"""``dutyloom report quota-need``: quota the open drafts would need if lodged today.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit
from dutyloom.clock import parse_day
from dutyloom.reports import quota_need


def register_report_quota_need(group: click.Group) -> None:
    """Add the quota-need report to the reports group."""

    @group.command("quota-need")
    @click.option("--as-of", "as_of_text", default=None, help="The day to read quota for.")
    @click.option("--limit", type=int, default=1000, show_default=True, help="How many drafts to read.")
    @click.pass_context
    def report_quota_need(ctx: click.Context, as_of_text: str | None, limit: int) -> int:
        """What the open drafts would take from each quota, short ones first."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = quota_need.build(repos, as_of=parse_day(as_of_text) if as_of_text else None, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="quota need")


__all__ = ["register_report_quota_need"]
