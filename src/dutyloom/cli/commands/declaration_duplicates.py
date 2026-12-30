"""``dutyloom declaration duplicates``: the same goods declared twice."""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.declarations import DeclarationService


@declarations_group.command("duplicates")
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def declaration_duplicates(ctx: click.Context, limit: int) -> int:
    """Declarations that look like the same goods declared twice."""
    app = app_of(ctx)
    with app.read() as repos:
        payload = DeclarationService(repos).duplicates(limit=limit)
    return emit_payload(ctx, payload, title="duplicate declarations")


__all__ = ["declaration_duplicates"]
