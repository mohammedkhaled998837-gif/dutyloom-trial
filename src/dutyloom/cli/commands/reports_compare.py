"""``dutyloom report trader-compare``: two traders side by side.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.reports import trader_compare


def register_report_compare(group: click.Group) -> None:
    """Add the trader-compare report to the reports group."""

    @group.command("trader-compare")
    @click.option("--left", "left_code", required=True, help="One trader code.")
    @click.option("--right", "right_code", required=True, help="The other trader code.")
    @click.pass_context
    def report_trader_compare(ctx: click.Context, left_code: str, right_code: str) -> int:
        """Two traders' figures in the same shape, with the differences that matter."""
        app = app_of(ctx)
        with app.read() as repos:
            comparison = trader_compare.build(repos, left_code=left_code, right_code=right_code)
        return emit_payload(ctx, comparison.to_dict(), title="trader comparison")


__all__ = ["register_report_compare"]
