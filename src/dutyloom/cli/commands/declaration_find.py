"""``dutyloom declaration find``: the declaration somebody is ringing about.

Its own module because the declarations module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, require_limit
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("find")
@click.argument("text")
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def declaration_find(ctx: click.Context, text: str, limit: int) -> int:
    """Find declarations by number, notes, shipment, trader, line or reference."""
    limit = require_limit(limit)
    app = app_of(ctx)
    with app.read() as repos:
        payload = DeclarationService(repos).find(text, limit=limit)
    return emit_payload(ctx, payload, title="declarations found")


__all__ = ["declaration_find"]
