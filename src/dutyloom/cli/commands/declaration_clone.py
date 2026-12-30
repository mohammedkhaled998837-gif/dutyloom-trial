"""``dutyloom declaration clone``: the same goods on a new shipment.

Its own module because the declarations module is at the size a reviewer can hold:
this command is one screen and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_reference


@declarations_group.command("clone")
@click.argument("source")
@click.option("--number", "number", required=True, help="Number for the new declaration.")
@click.option("--shipment", "shipment_reference", required=True, help="The shipment the copy is for.")
@click.option("--dry-run", is_flag=True, help="Make the copy and undo it, so the report is real.")
@click.pass_context
def declaration_clone(
    ctx: click.Context, source: str, number: str, shipment_reference: str, dry_run: bool
) -> int:
    """Copy a declaration's header and lines onto a new draft."""
    app = app_of(ctx)
    with app.write() as repos:
        original = require_declaration(repos, source)
        shipment = repos.shipments.require_by_reference(shipment_reference.strip())
        service = DeclarationService(repos)
        cloned = plan_or_apply(
            repos,
            dry_run,
            lambda: service.clone(
                original.id,
                number=require_reference(number, field="declaration number"),
                shipment_id=shipment.id,
            ),
        )
        detail = cloned.to_dict()
        detail["dry_run"] = dry_run
        detail["lines"] = [line.to_dict() for line in repos.declarations.lines(cloned.id)]
    return emit_payload(
        ctx,
        {"rows": [detail], "declaration": cloned.number, "copied_from": original.number},
        title="declaration copied",
    )


__all__ = ["declaration_clone"]
