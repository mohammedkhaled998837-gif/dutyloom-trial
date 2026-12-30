"""``dutyloom report classification-check``: lines filed under an unexpected heading.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit, require_trader
from dutyloom.domain.validation import require_code
from dutyloom.reports import classification_check


def register_report_classification(group: click.Group) -> None:
    """Add the classification-check report to the reports group."""

    @group.command("classification-check")
    @click.option("--trader", "trader_code", default=None)
    @click.option(
        "--min-samples",
        type=int,
        default=classification_check.MIN_SAMPLES,
        show_default=True,
        help="Earlier lines a description needs.",
    )
    @click.option("--limit", type=int, default=1000, show_default=True)
    @click.pass_context
    def report_classification_check(
        ctx: click.Context, trader_code: str | None, min_samples: int, limit: int
    ) -> int:
        """Draft lines whose heading breaks with how the same goods were filed before."""
        limit = require_limit(limit)
        if min_samples < 1:
            raise click.BadParameter("must be at least 1", param_hint="--min-samples")
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            report = classification_check.build(
                repos, trader_id=trader_id, min_samples=min_samples, limit=limit
            )
        return emit_payload(ctx, report.to_dict(), title="classification check")


__all__ = ["register_report_classification"]
