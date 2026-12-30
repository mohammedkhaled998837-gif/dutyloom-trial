"""``dutyloom declaration edit-line``: fixing a line before it is lodged.

Its own module because the lines module is at the size a reviewer can hold: this is
one command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.domain.declarations import DeclarationService
from dutyloom.money import Money
from dutyloom.quantity import Quantity


@declarations_group.command("edit-line")
@click.option("--declaration", "number", required=True)
@click.option("--line", "line_id", required=True)
@click.option("--description", default=None)
@click.option("--heading", help="Correct the tariff heading.")
@click.option("--quantity", default=None)
@click.option("--unit-price", default=None)
@click.option("--origin", "origin_country", default=None)
@click.option("--dry-run", is_flag=True, help="Change the line and undo it, so the report is real.")
@click.pass_context
def declaration_edit_line(
    ctx: click.Context,
    number: str,
    line_id: str,
    description: str | None,
    heading: str | None,
    quantity: str | None,
    unit_price: str | None,
    origin_country: str | None,
    dry_run: bool,
) -> int:
    """Correct a line's heading, quantity, price, origin or description on a draft or amendment."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        line = plan_or_apply(
            repos,
            dry_run,
            lambda: service.edit_line(
                declaration.id,
                line_id,
                description=description,
                heading_id=repos.tariff.require_by_code(heading).id if heading is not None else None,
                quantity=Quantity.parse(quantity) if quantity is not None else None,
                unit_price=Money.parse(unit_price) if unit_price is not None else None,
                origin_country=origin_country,
            ),
        )
    detail = line.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(
        ctx,
        {**detail, "line": line.id, "declaration": declaration.number, "rows": [detail]},
        title="line changed",
    )


def register_line_views(group: click.Group) -> None:
    """Attach the line views to the declarations group."""
    group.add_command(_lines_command())
    group.add_command(_move_command())
    group.add_command(_split_command())
    group.add_command(_reorder_command())
    group.add_command(_duplicate_command())


def _lines_command() -> click.Command:
    @click.command("lines")
    @click.argument("number")
    @click.pass_context
    def declaration_lines_list(ctx: click.Context, number: str) -> int:
        """Each line with what it was charged, where the declaration has been assessed."""
        app = app_of(ctx)
        with app.read() as repos:
            declaration = require_declaration(repos, number)
            payload = DeclarationService(repos).lines_with_charges(declaration.id)
        return emit_payload(ctx, payload, title="declaration lines")

    return declaration_lines_list


def _move_command() -> click.Command:
    @click.command("move-line")
    @click.option("--declaration", "number", required=True, help="The declaration the line is on now.")
    @click.option("--line", "line_id", required=True)
    @click.option("--to", "target", required=True, help="The declaration the line moves to.")
    @click.option("--dry-run", is_flag=True, help="Move the line and undo it, so the report is real.")
    @click.pass_context
    def declaration_move_line(
        ctx: click.Context, number: str, line_id: str, target: str, dry_run: bool
    ) -> int:
        """Move a line onto another draft declaration of the same trader."""
        app = app_of(ctx)
        with app.write() as repos:
            source = require_declaration(repos, number)
            destination = require_declaration(repos, target)
            service = DeclarationService(repos)
            line = plan_or_apply(
                repos,
                dry_run,
                lambda: service.move_line(source.id, line_id, target_declaration_id=destination.id),
            )
        detail = line.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {**detail, "line": line.id, "declaration": destination.number, "rows": [detail]},
            title="line moved",
        )

    return declaration_move_line


def _split_command() -> click.Command:
    @click.command("split-line")
    @click.option("--declaration", "number", required=True)
    @click.option("--line", "line_id", required=True)
    @click.option(
        "--quantity",
        required=True,
        help="How much of the line moves onto the new line; the rest stays where it is.",
    )
    @click.option("--dry-run", is_flag=True, help="Split the line and undo it, so the report is real.")
    @click.pass_context
    def declaration_split_line(
        ctx: click.Context, number: str, line_id: str, quantity: str, dry_run: bool
    ) -> int:
        """Split part of a line's quantity onto a new line on the same declaration."""
        app = app_of(ctx)
        with app.write() as repos:
            declaration = require_declaration(repos, number)
            service = DeclarationService(repos)
            kept, split = plan_or_apply(
                repos,
                dry_run,
                lambda: service.split_line(declaration.id, line_id, quantity=Quantity.parse(quantity)),
            )
        return emit_payload(
            ctx,
            {
                "declaration": declaration.number,
                "line": kept.id,
                "quantity": kept.quantity.format(),
                "new_line": split.id,
                "new_quantity": split.quantity.format(),
                "rows": [kept.to_dict(), split.to_dict()],
            },
            title="line split",
        )

    return declaration_split_line


def _reorder_command() -> click.Command:
    @click.command("reorder-line")
    @click.option("--declaration", "number", required=True)
    @click.option("--line", "line_id", required=True)
    @click.option(
        "--to", "position", required=True, type=int, help="The position the line moves to, 1 first."
    )
    @click.option("--dry-run", is_flag=True, help="Move the line and undo it, so the report is real.")
    @click.pass_context
    def declaration_reorder_line(
        ctx: click.Context, number: str, line_id: str, position: int, dry_run: bool
    ) -> int:
        """Put a line at a position in the declaration's list before it is lodged."""
        app = app_of(ctx)
        with app.write() as repos:
            declaration = require_declaration(repos, number)
            service = DeclarationService(repos)
            lines = plan_or_apply(
                repos, dry_run, lambda: service.reorder_line(declaration.id, line_id, position=position)
            )
        rows = [{"line_no": line.line_no, "id": line.id, "description": line.description} for line in lines]
        return emit_payload(
            ctx,
            {"declaration": declaration.number, "lines": len(rows), "rows": rows},
            title="lines reordered",
        )

    return declaration_reorder_line


def _duplicate_command() -> click.Command:
    @click.command("duplicate-line")
    @click.option("--declaration", "number", required=True)
    @click.option("--line", "line_id", required=True)
    @click.option("--quantity", default=None, help="The copy's quantity, when it differs from the line.")
    @click.option("--dry-run", is_flag=True, help="Copy the line and undo it, so the report is real.")
    @click.pass_context
    def declaration_duplicate_line(
        ctx: click.Context, number: str, line_id: str, quantity: str | None, dry_run: bool
    ) -> int:
        """Copy a line onto the end of the same declaration, references and all."""
        app = app_of(ctx)
        with app.write() as repos:
            declaration = require_declaration(repos, number)
            service = DeclarationService(repos)
            line = plan_or_apply(
                repos,
                dry_run,
                lambda: service.duplicate_line(
                    declaration.id,
                    line_id,
                    quantity=Quantity.parse(quantity) if quantity is not None else None,
                ),
            )
        detail = line.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {**detail, "line": line.id, "declaration": declaration.number, "rows": [detail]},
            title="line duplicated",
        )

    return declaration_duplicate_line


register_line_views(declarations_group)


__all__ = ["declaration_edit_line", "register_line_views"]
