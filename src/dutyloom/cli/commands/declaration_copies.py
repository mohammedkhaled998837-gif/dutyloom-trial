"""``dutyloom declaration duplicate|split``: copying a declaration's lines.

Split from the declarations module once it reached the size a reviewer can hold. Both commands
create a new draft from an existing one, and both offer a plan: the copy is read before it exists.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("duplicate")
@click.option("--declaration", "number", required=True, help="The declaration to copy.")
@click.option("--number", "new_number", required=True, help="Number for the new declaration.")
@click.option("--shipment", "shipment_reference", required=True, help="The shipment it arrives on.")
@click.option("--dry-run", is_flag=True, help="Copy the declaration and undo it, so the report is real.")
@click.pass_context
def declaration_duplicate(
    ctx: click.Context, number: str, new_number: str, shipment_reference: str, dry_run: bool
) -> int:
    """Copy a declaration's lines onto a new one for a repeat shipment."""
    app = app_of(ctx)
    with app.write() as repos:
        source = require_declaration(repos, number)
        shipment = repos.shipments.require_by_reference(shipment_reference)
        service = DeclarationService(repos)
        created = plan_or_apply(
            repos,
            dry_run,
            lambda: service.duplicate(source.id, number=new_number, shipment_id=shipment.id),
        )
    detail = created.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "declaration": created.number, "rows": [detail]}, title="declaration")


@declarations_group.command("split")
@click.option("--declaration", "number", required=True, help="The declaration being split.")
@click.option("--number", "new_number", required=True, help="Number for the new declaration.")
@click.option(
    "--line",
    "line_ids",
    multiple=True,
    required=True,
    help="A line that moves to the new declaration. Repeat for each.",
)
@click.option("--dry-run", is_flag=True, help="Split the declaration and undo it, so the report is real.")
@click.pass_context
def declaration_split(
    ctx: click.Context, number: str, new_number: str, line_ids: tuple[str, ...], dry_run: bool
) -> int:
    """Move some of a declaration's lines onto a new declaration for the same shipment."""
    app = app_of(ctx)
    with app.write() as repos:
        source = require_declaration(repos, number)
        service = DeclarationService(repos)
        kept, created = plan_or_apply(
            repos,
            dry_run,
            lambda: service.split(source.id, number=new_number, line_ids=list(line_ids)),
        )
        source_lines = [line.to_dict() for line in repos.declarations.lines(kept.id)]
        created_lines = [line.to_dict() for line in repos.declarations.lines(created.id)]
    payload = {
        "declaration": kept.number,
        "split_into": created.number,
        "kept_lines": len(source_lines),
        "moved_lines": len(created_lines),
        "rows": created_lines,
    }
    return emit_payload(ctx, payload, title="declaration split")


__all__ = ["declaration_duplicate", "declaration_split"]
