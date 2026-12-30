"""``dutyloom report compliance-pack``: one consignment's checks in a single answer.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.reports import classification_check, compliance_pack


def register_report_compliance(group: click.Group) -> None:
    """Add the compliance-pack report to the reports group."""

    @group.command("compliance-pack")
    @click.option("--shipment", "reference", required=True, help="The shipment's reference.")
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
        default=classification_check.MIN_SAMPLES,
        show_default=True,
        help="Earlier lines a comparison needs.",
    )
    @click.pass_context
    def report_compliance_pack(
        ctx: click.Context, reference: str, threshold_pct: int, min_samples: int
    ) -> int:
        """Price, classification and origin checks plus readiness for one shipment."""
        if threshold_pct <= 0 or threshold_pct >= 100:
            raise click.BadParameter("must be between 1 and 99", param_hint="--threshold")
        if min_samples < 1:
            raise click.BadParameter("must be at least 1", param_hint="--min-samples")
        app = app_of(ctx)
        with app.read() as repos:
            pack = compliance_pack.build(
                repos,
                reference=reference,
                threshold_bp=threshold_pct * 100,
                min_samples=min_samples,
            )
        return emit_payload(ctx, pack.to_dict(), title="compliance pack")


__all__ = ["register_report_compliance"]
