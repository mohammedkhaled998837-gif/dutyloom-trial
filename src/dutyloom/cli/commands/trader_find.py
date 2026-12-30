"""``dutyloom trader find``: the account somebody is ringing about.

Its own module because the traders module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit
from dutyloom.domain.traders import TraderDirectoryService


def register_trader_find(group: click.Group) -> None:
    """Add the find command to the traders group."""

    @group.command("find")
    @click.argument("text")
    @click.option("--limit", type=int, default=50, show_default=True)
    @click.pass_context
    def trader_find(ctx: click.Context, text: str, limit: int) -> int:
        """Find a trader by code, name, tax id, email or notes, with where they stand."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            payload = TraderDirectoryService(repos).find(text, limit=limit)
        return emit_payload(ctx, payload, title="traders found")


__all__ = ["register_trader_find"]
