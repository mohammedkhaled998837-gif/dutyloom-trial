"""``dutyloom declaration compare``: what an amendment changed."""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, require_declaration
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("compare")
@click.argument("number")
@click.option("--from", "before", type=int, default=None, help="The earlier version.")
@click.option("--to", "after", type=int, default=None, help="The later version.")
@click.pass_context
def declaration_compare(ctx: click.Context, number: str, before: int | None, after: int | None) -> int:
    """What an amendment changed, line by line and in the total."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = DeclarationService(repos).compare(declaration.id, before=before, after=after)
    return emit_payload(ctx, {**payload, "rows": payload["changes"]}, title="amendment comparison")


__all__ = ["declaration_compare"]
