"""``dutyloom payment allocate-held``: putting held money onto the charges it answers.

Its own module because the payments module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_trader
from dutyloom.domain.allocation_sweep import sweep
from dutyloom.domain.validation import require_code


def register_payment_sweep(group: click.Group) -> None:
    """Add the sweep command to the payments group."""

    @group.command("allocate-held")
    @click.option("--trader", "trader_code", default=None, help="Only this trader's payments.")
    @click.option("--dry-run", is_flag=True, help="Say what would be applied, without applying it.")
    @click.pass_context
    def payment_allocate_held(ctx: click.Context, trader_code: str | None, dry_run: bool) -> int:
        """Apply every payment still holding money to its own trader's oldest charges."""
        app = app_of(ctx)
        with app.write() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            result = sweep(repos, trader_id=trader_id, dry_run=dry_run)
        return emit_payload(ctx, result.to_dict(), title="money allocated")


__all__ = ["register_payment_sweep"]
