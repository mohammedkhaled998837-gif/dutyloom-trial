"""``dutyloom report lodgement-preview``: one consignment's charge, before it is lodged.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.reports import consignment_preview


def register_report_lodgement(group: click.Group) -> None:
    """Add the lodgement-preview report to the reports group."""

    @group.command("lodgement-preview")
    @click.option("--shipment", "reference", required=True, help="The shipment's reference.")
    @click.pass_context
    def report_lodgement_preview(ctx: click.Context, reference: str) -> int:
        """What lodging every draft on this shipment would charge, and where quota is short."""
        app = app_of(ctx)
        with app.read() as repos:
            report = consignment_preview.build(repos, reference=reference)
        return emit_payload(ctx, report.to_dict(), title="lodgement preview")


__all__ = ["register_report_lodgement"]
