"""``dutyloom trader letter`` and ``trader letters``: the words that chase money.

Split from the trader commands because these two are about writing to a customer rather than
keeping the customer's record: the record commands stay in ``traders``, and the letters live
here with their own output shape.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.traders import traders_group
from dutyloom.cli.common import app_of, emit_payload, require_trader
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money
from dutyloom.reports import letter as letter_report


@traders_group.command("letter")
@click.option("--trader", "trader_code", required=True)
@click.option("--greeting", default=None, help="Replace the opening line of the letter.")
@click.pass_context
def trader_letter(ctx: click.Context, trader_code: str, greeting: str | None) -> int:
    """A dunning letter built from this trader's own ledger, ready to read before sending."""
    app = app_of(ctx)
    with app.read() as repos:
        trader = require_trader(repos, trader_code)
        letter = letter_report.build(repos, trader.id, greeting=greeting)
    if letter.balance.cents == 0 and letter.interest.cents == 0:
        raise DutyloomError(
            ErrorCode.INVALID_TRANSITION,
            "this trader owes nothing, so there is no letter to write",
            details={"trader": trader.code},
        )
    return emit_payload(ctx, letter.to_dict(), title="letter")


@traders_group.command("letters")
@click.option("--min-balance", default=None, help="Only traders owing at least this much.")
@click.option("--limit", type=int, default=50, show_default=True)
@click.option("--by-reason", is_flag=True, help="Group the pile by why each letter is written.")
@click.pass_context
def trader_letters(ctx: click.Context, min_balance: str | None, limit: int, by_reason: bool) -> int:
    """A letter for every trader past the floor, biggest balance first."""
    if limit < 1:
        raise click.BadParameter("limit has to be at least 1", param_hint="--limit")
    app = app_of(ctx)
    floor = Money.parse(min_balance) if min_balance else None
    with app.read() as repos:
        letters = letter_report.build_all(repos, min_balance=floor, limit=limit)
    if by_reason:
        groups = letter_report.group_by_reason(letters)
        return emit_payload(
            ctx,
            {
                "count": len(letters),
                "groups": {
                    reason: [letter.to_dict() for letter in group] for reason, group in groups.items()
                },
                "counts": {reason: len(group) for reason, group in groups.items()},
            },
            title="letters",
        )
    return emit_payload(
        ctx,
        {"count": len(letters), "rows": [letter.to_dict() for letter in letters]},
        title="letters",
    )


__all__ = ["register_letter_commands"]


def register_letter_commands(group: click.Group) -> None:
    """Attach the letter commands to the traders group."""
    for command in (trader_letter, trader_letters):
        group.add_command(command)
