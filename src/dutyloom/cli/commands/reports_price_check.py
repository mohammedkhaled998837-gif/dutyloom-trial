"""``dutyloom report price-check``: draft lines priced well under their heading's history.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit, require_trader
from dutyloom.domain.validation import require_code
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.reports import price_check


def register_report_price_check(group: click.Group) -> None:
    """Add the price-check report to the reports group."""

    @group.command("price-check")
    @click.option("--trader", "trader_code", default=None)
    @click.option("--heading", "heading_code", default=None, help="Only this heading.")
    @click.option(
        "--threshold",
        "threshold_pct",
        type=int,
        default=25,
        show_default=True,
        help="How far below the median counts, in percent.",
    )
    @click.option(
        "--min-samples",
        type=int,
        default=price_check.MIN_SAMPLES,
        show_default=True,
        help="Earlier lines a heading needs before its median counts.",
    )
    @click.option("--limit", type=int, default=1000, show_default=True)
    @click.pass_context
    def report_price_check(
        ctx: click.Context,
        trader_code: str | None,
        heading_code: str | None,
        threshold_pct: int,
        min_samples: int,
        limit: int,
    ) -> int:
        """Draft lines far below what the same trader paid for the same heading."""
        limit = require_limit(limit)
        if threshold_pct <= 0 or threshold_pct >= 100:
            raise click.BadParameter("must be between 1 and 99", param_hint="--threshold")
        if min_samples < 1:
            raise click.BadParameter("must be at least 1", param_hint="--min-samples")
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            try:
                report = price_check.build(
                    repos,
                    threshold_bp=threshold_pct * 100,
                    trader_id=trader_id,
                    heading_code=heading_code,
                    min_samples=min_samples,
                    limit=limit,
                )
            except LookupError as missing:
                raise DutyloomError(ErrorCode.NOT_FOUND, str(missing)) from missing
        return emit_payload(ctx, report.to_dict(), title="price check")


__all__ = ["register_report_price_check"]
