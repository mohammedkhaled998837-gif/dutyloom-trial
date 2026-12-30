"""``dutyloom report merge-candidates``: drafts that look like one consignment split in two.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit
from dutyloom.reports import merge_candidates


def register_report_merge(group: click.Group) -> None:
    """Add the merge-candidates report to the reports group."""

    @group.command("merge-candidates")
    @click.option("--limit", type=int, default=500, show_default=True, help="How many drafts to read.")
    @click.pass_context
    def report_merge_candidates(ctx: click.Context, limit: int) -> int:
        """Shipments carrying more than one open draft declaration."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = merge_candidates.build(repos, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="merge candidates")


__all__ = ["register_report_merge"]
