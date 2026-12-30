"""``dutyloom shipment file``: the whole file for one consignment.

Its own module because the shipments module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.shipment_file import ShipmentFileService


def register_shipment_file(group: click.Group) -> None:
    """Add the file command to the shipments group."""

    @group.command("file")
    @click.argument("reference")
    @click.pass_context
    def shipment_file(ctx: click.Context, reference: str) -> int:
        """Everything filed against one consignment: declarations, papers, money, bond room."""
        app = app_of(ctx)
        with app.read() as repos:
            file = ShipmentFileService(repos).file_for(reference)
        return emit_payload(ctx, file.to_dict(), title="shipment file")


__all__ = ["register_shipment_file"]
