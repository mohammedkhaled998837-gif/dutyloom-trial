"""``dutyloom payment find``: the payment the bank or the trader is holding.

Its own module because the payments module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit, require_trader
from dutyloom.clock import parse_bound
from dutyloom.domain.payment_search import PaymentSearchService
from dutyloom.domain.validation import require_code


def register_payment_find(group: click.Group) -> None:
    """Add the find command to the payments group."""

    @group.command("find")
    @click.option("--reference", default=None, help="Part of the bank reference.")
    @click.option("--amount", default=None, help="The exact amount, e.g. 889.83.")
    @click.option("--trader", "trader_code", default=None)
    @click.option("--since", "since_text", default=None, help="ISO-8601 instant received on or after.")
    @click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
    @click.option("--unapplied-only", is_flag=True, help="Only payments still holding money.")
    @click.option("--limit", type=int, default=200, show_default=True)
    @click.pass_context
    def payment_find(
        ctx: click.Context,
        reference: str | None,
        amount: str | None,
        trader_code: str | None,
        since_text: str | None,
        until_text: str | None,
        unapplied_only: bool,
        limit: int,
    ) -> int:
        """Find a payment by reference, amount, trader or day."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            payload = PaymentSearchService(repos).find(
                reference=reference,
                amount=amount,
                trader_id=trader_id,
                start=parse_bound(since_text, repos.session.timezone) if since_text else None,
                end=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
                unapplied_only=unapplied_only,
                limit=limit,
            )
        return emit_payload(ctx, payload, title="payments found")


__all__ = ["register_payment_find"]
