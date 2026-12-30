"""``dutyloom trader balance``: what a trader owes and what they are holding.

Its own module because the traders module is at the size a reviewer can hold: this
command is one screen and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, require_trader
from dutyloom.domain.traders import TraderBalanceService
from dutyloom.domain.validation import require_code


@click.group(name="balance")
def balance_group() -> None:
    """Read a trader's whole position."""


def register_trader_balance(group: click.Group) -> None:
    """Add the balance command to the traders group."""

    @group.command("balance")
    @click.argument("code")
    @click.pass_context
    def trader_balance(ctx: click.Context, code: str) -> int:
        """What a trader owes, what the broker holds for them, and the net."""
        app = app_of(ctx)
        with app.read() as repos:
            trader = require_trader(repos, require_code(code))
            balance = TraderBalanceService(repos).balance_for(trader.id)
        detail = balance.to_dict()
        return emit_payload(ctx, {**detail, "rows": [detail]}, title="trader balance")


__all__ = ["balance_group", "register_trader_balance"]
