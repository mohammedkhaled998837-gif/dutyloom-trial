"""``dutyloom shipment close`` and ``shipment closable``: finishing a consignment.

Its own module because the shipments module is at the size a reviewer can hold: these are two
commands about one subject and belong beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_limit
from dutyloom.domain.shipments import ShipmentService
from dutyloom.errors import ExitCode
from dutyloom.reports import shipment_closeout as closeout_report


def register_shipment_close(group: click.Group) -> None:
    """Add the close and closable commands to the shipments group."""

    @group.command("close")
    @click.argument("reference")
    @click.option("--dry-run", is_flag=True, help="Close it and undo it, so the report is real.")
    @click.pass_context
    def shipment_close(ctx: click.Context, reference: str, dry_run: bool) -> int:
        """Close a shipment once every declaration on it has cleared."""
        app = app_of(ctx)
        with app.write() as repos:
            shipment = repos.shipments.require_by_reference(reference.strip())
            service = ShipmentService(repos)
            closed = plan_or_apply(repos, dry_run, lambda: service.close(shipment.id))
        detail = closed.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {**detail, "shipment": closed.reference, "rows": [detail]},
            title="shipment closed",
        )

    @group.command("closable")
    @click.argument("reference")
    @click.pass_context
    def shipment_closable(ctx: click.Context, reference: str) -> int:
        """Whether a shipment can be closed now, and what is stopping it."""
        app = app_of(ctx)
        with app.read() as repos:
            shipment = repos.shipments.require_by_reference(reference.strip())
            answer = ShipmentService(repos).closable(shipment.id)
        status = emit_payload(ctx, {**answer, "rows": [answer]}, title="shipment closable")
        return status if answer["closable"] else int(ExitCode.PARTIAL)

    @group.command("reopen")
    @click.argument("reference")
    @click.option("--reason", required=True, help="Why the consignment is back in the book.")
    @click.option("--dry-run", is_flag=True, help="Reopen it and undo it, so the report is real.")
    @click.pass_context
    def shipment_reopen(ctx: click.Context, reference: str, reason: str, dry_run: bool) -> int:
        """Put a closed shipment back in the book when it was closed too early."""
        app = app_of(ctx)
        with app.write() as repos:
            shipment = repos.shipments.require_by_reference(reference.strip())
            service = ShipmentService(repos)
            reopened = plan_or_apply(repos, dry_run, lambda: service.reopen(shipment.id, reason=reason))
        detail = reopened.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {**detail, "shipment": reopened.reference, "rows": [detail]},
            title="shipment reopened",
        )

    @group.command("closeout")
    @click.option("--limit", type=int, default=1000, show_default=True, help="How many shipments to read.")
    @click.pass_context
    def shipment_closeout(ctx: click.Context, limit: int) -> int:
        """Which consignments can be closed now, and what is keeping the rest open."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = closeout_report.build(repos, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="shipment closeout")


__all__ = ["register_shipment_close"]
