"""``dutyloom declaration history``: how one declaration got where it is.

Its own module because the lifecycle module is at the size a reviewer can hold: this
command is one screen and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, require_declaration
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("history")
@click.argument("number")
@click.option("--limit", type=int, default=200, show_default=True)
@click.pass_context
def declaration_history(ctx: click.Context, number: str, limit: int) -> int:
    """Everything that happened to one declaration, oldest first."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = DeclarationService(repos).history(declaration.id, limit=limit)
    return emit_payload(ctx, {**payload, "rows": payload["events"]}, title="declaration history")


__all__ = ["declaration_history"]
