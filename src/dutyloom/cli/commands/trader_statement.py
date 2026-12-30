"""``dutyloom trader statement``: a trader's account for a period, on one page.

Its own module because the traders module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_trader
from dutyloom.clock import parse_bound
from dutyloom.domain.trader_statement import TraderStatementService
from dutyloom.domain.validation import require_code


def register_trader_statement(group: click.Group) -> None:
    """Add the statement command to the traders group."""

    @group.command("statement")
    @click.argument("code")
    @click.option("--from", "since_text", required=True, help="ISO-8601 instant the period starts at.")
    @click.option("--to", "until_text", required=True, help=WINDOW_END_HELP)
    @click.pass_context
    def trader_statement(ctx: click.Context, code: str, since_text: str, until_text: str) -> int:
        """What a trader owed at the start, what moved, and what they owe now."""
        app = app_of(ctx)
        with app.read() as repos:
            trader = require_trader(repos, require_code(code))
            statement = TraderStatementService(repos).statement(
                trader.id,
                start=parse_bound(since_text, repos.session.timezone),
                end=parse_bound(until_text, repos.session.timezone, upper=True),
            )
        return emit_payload(ctx, statement.to_dict(), title="trader statement")


__all__ = ["register_trader_statement"]
