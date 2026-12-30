"""``dutyloom declaration valuation``: how the customs value was built."""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, require_declaration
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("valuation")
@click.argument("number")
@click.pass_context
def declaration_valuation(ctx: click.Context, number: str) -> int:
    """How the customs value of a declaration was built, line by line."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = DeclarationService(repos).valuation(declaration.id)
    return emit_payload(ctx, {**payload, "rows": payload["rows"]}, title="declaration valuation")


__all__ = ["declaration_valuation"]
