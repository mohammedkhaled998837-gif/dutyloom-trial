"""``dutyloom payment receipt`` and ``payment receipts``: the proof a trader is given.

Its own module because the payments module is at the size a reviewer can hold: these are two
commands about one subject and belong beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit, require_trader
from dutyloom.domain.receipts import ReceiptService
from dutyloom.domain.validation import require_code


def register_payment_receipts(group: click.Group) -> None:
    """Add the receipt commands to the payments group."""

    @group.command("receipt")
    @click.option("--payment", "payment_id", required=True)
    @click.pass_context
    def payment_receipt(ctx: click.Context, payment_id: str) -> int:
        """One payment as the trader is shown it, with the declarations it settled."""
        app = app_of(ctx)
        with app.read() as repos:
            receipt = ReceiptService(repos).receipt(payment_id)
        return emit_payload(ctx, receipt.to_dict(), title="receipt")

    @group.command("receipts")
    @click.option("--trader", "trader_code", required=True)
    @click.option("--limit", type=int, default=50, show_default=True)
    @click.pass_context
    def payment_receipts(ctx: click.Context, trader_code: str, limit: int) -> int:
        """A trader's payments as receipts, newest first."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            trader = require_trader(repos, require_code(trader_code, field="trader code"))
            payload = ReceiptService(repos).for_trader(trader.id, limit=limit)
        return emit_payload(ctx, payload, title="receipts")


__all__ = ["register_payment_receipts"]
