"""``dutyloom report credit-ceiling``: the room left under each trader's ceiling.

Kept out of the other report modules because it reads one thing: the ceiling on a
trader and what is owed against it.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.common import app_of, emit_payload
from dutyloom.reports import credit_ceiling


@reports_group.command("credit-ceiling")
@click.pass_context
def report_credit_ceiling(ctx: click.Context) -> int:
    """Each trader's ceiling against what they owe, worst position first."""
    app = app_of(ctx)
    with app.read() as repos:
        report = credit_ceiling.build(repos)
    return emit_payload(ctx, report.to_dict(), title="credit ceilings")


__all__ = ["report_credit_ceiling"]
