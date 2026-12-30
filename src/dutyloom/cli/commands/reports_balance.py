"""``dutyloom report balance``: what is left on one declaration, and why.

The ageing report answers "how much is owed" across the book, and `trader duty` answers it per
trader. Neither says why a particular number is what it is: how much was charged, how much came in,
how much went back, how much was abandoned and whether the file was voided. That breakdown is what
the broker needs when a client rings about one declaration, and it is read from the same
``balance_for`` the ledger uses.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import app_of, current_assessment, emit_payload, require_declaration
from dutyloom.ledger import balance_for


@reports_group.command("balance")
@click.option("--declaration", "number", required=True, help="The declaration to read.")
@click.pass_context
def report_balance(ctx: click.Context, number: str) -> int:
    """One declaration's charge, what has come off it, and what is left."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        balance = balance_for(repos, assessment)
        payload = {
            **balance.to_dict(),
            "declaration": declaration.number,
            "state": declaration.state.value,
            "assessment": assessment.id,
            "version": assessment.version,
            "rows": [{"declaration": declaration.number, **balance.to_dict()}],
        }
    return emit_payload(ctx, payload, title="balance")


__all__ = ["report_balance"]
