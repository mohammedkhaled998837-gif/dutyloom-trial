"""``dutyloom licence find``: the licence a caller is quoting.

Its own module because the licences module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit
from dutyloom.domain.licences import LicenceService


def register_licence_find(group: click.Group) -> None:
    """Add the find command to the licences group."""

    @group.command("find")
    @click.argument("text")
    @click.option("--limit", type=int, default=50, show_default=True)
    @click.pass_context
    def licence_find(ctx: click.Context, text: str, limit: int) -> int:
        """Find a licence by reference, authority, heading or trader."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            payload = LicenceService(repos).find(text, limit=limit)
        return emit_payload(ctx, payload, title="licences found")


__all__ = ["register_licence_find"]
