"""``dutyloom declaration lodge-batch``: a consignment lodged in one pass.

Its own module because the declarations modules are at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.lodgement_batch import lodge_shipment, release_shipment
from dutyloom.errors import ExitCode


@declarations_group.command("lodge-batch")
@click.option("--shipment", "reference", required=True, help="The shipment whose drafts are lodged.")
@click.option("--dry-run", is_flag=True, help="Say which drafts would be lodged, without lodging.")
@click.pass_context
def declaration_lodge_batch(ctx: click.Context, reference: str, dry_run: bool) -> int:
    """Lodge every ready draft on a shipment, naming the ones left behind."""
    app = app_of(ctx)
    with app.write() as repos:
        shipment = repos.shipments.require_by_reference(reference.strip())
        result = lodge_shipment(repos, shipment.id, dry_run=dry_run)
    payload = {**result.to_dict(), "shipment": shipment.reference}
    status = emit_payload(ctx, payload, title="lodgement batch")
    if result.complete:
        return status
    return int(ExitCode.PARTIAL)


@declarations_group.command("release-batch")
@click.option("--shipment", "reference", required=True, help="The shipment whose declarations are released.")
@click.option("--dry-run", is_flag=True, help="Say which would be released, without releasing.")
@click.pass_context
def declaration_release_batch(ctx: click.Context, reference: str, dry_run: bool) -> int:
    """Release every paid declaration on a shipment, naming what is still standing."""
    app = app_of(ctx)
    with app.write() as repos:
        shipment = repos.shipments.require_by_reference(reference.strip())
        result = release_shipment(repos, shipment.id, dry_run=dry_run)
    payload = {**result.to_dict(), "shipment": shipment.reference}
    status = emit_payload(ctx, payload, title="release batch")
    if result.complete:
        return status
    return int(ExitCode.PARTIAL)


__all__ = ["declaration_lodge_batch", "declaration_release_batch"]
