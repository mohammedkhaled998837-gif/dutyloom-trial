"""``dutyloom declaration summary``: where one declaration stands, on one screen.

Its own module because the declarations module is at the size a reviewer can hold: this is
one command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, require_declaration
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("summary")
@click.argument("number")
@click.pass_context
def declaration_summary(ctx: click.Context, number: str) -> int:
    """Where one declaration stands: state, goods, charge, balance and hold."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = DeclarationService(repos).summary(declaration.id)
    return emit_payload(ctx, {**payload, "rows": [payload]}, title="declaration summary")


__all__ = ["declaration_summary"]
