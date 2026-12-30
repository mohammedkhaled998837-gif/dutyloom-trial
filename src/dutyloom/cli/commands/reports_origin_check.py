"""``dutyloom report origin-check``: lines claiming an origin the goods never came from.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit, require_trader
from dutyloom.domain.validation import require_code
from dutyloom.reports import origin_check


def register_report_origin_check(group: click.Group) -> None:
    """Add the origin-check report to the reports group."""

    @group.command("origin-check")
    @click.option("--trader", "trader_code", default=None)
    @click.option(
        "--min-samples",
        type=int,
        default=origin_check.MIN_SAMPLES,
        show_default=True,
        help="Earlier lines a description needs.",
    )
    @click.option("--limit", type=int, default=1000, show_default=True)
    @click.pass_context
    def report_origin_check(ctx: click.Context, trader_code: str | None, min_samples: int, limit: int) -> int:
        """Draft lines whose origin breaks with how the same goods arrived before."""
        limit = require_limit(limit)
        if min_samples < 1:
            raise click.BadParameter("must be at least 1", param_hint="--min-samples")
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            report = origin_check.build(repos, trader_id=trader_id, min_samples=min_samples, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="origin check")


__all__ = ["register_report_origin_check"]
