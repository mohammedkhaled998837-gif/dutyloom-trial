"""``dutyloom tariff quote``: what one line of goods would be charged.

Its own module because the tariff module is at the size a reviewer can hold: this is one
command and belongs beside the others without crowding them.
"""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.quotes import QuoteService


def register_tariff_quote(group: click.Group) -> None:
    """Add the quote command to the tariff group."""

    @group.command("quote")
    @click.option("--heading", "heading_code", required=True, help="Tariff heading code.")
    @click.option("--quantity", required=True, help="How many units of the heading's unit.")
    @click.option("--unit-price", required=True, help="Price per unit, in dollars.")
    @click.option("--origin", "origin_country", default=None, help="Origin country code.")
    @click.option("--program", "program_code", default=None, help="Preference program to test.")
    @click.option("--certificate", "certificate_ref", default=None, help="The certificate it needs.")
    @click.pass_context
    def tariff_quote(
        ctx: click.Context,
        heading_code: str,
        quantity: str,
        unit_price: str,
        origin_country: str | None,
        program_code: str | None,
        certificate_ref: str | None,
    ) -> int:
        """Charge one hypothetical line under today's schedule, preference and quota."""
        app = app_of(ctx)
        with app.read() as repos:
            quote = QuoteService(repos).quote_line(
                heading_code=heading_code,
                quantity=quantity,
                unit_price=unit_price,
                origin_country=origin_country,
                program_code=program_code,
                certificate_ref=certificate_ref,
            )
        detail = quote.to_dict()
        return emit_payload(ctx, {**detail, "rows": [detail]}, title="quote")

    @group.command("quote-file")
    @click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.pass_context
    def tariff_quote_file(ctx: click.Context, path: Path) -> int:
        """Quote every line of an invoice-shaped CSV, with what the lines come to."""
        app = app_of(ctx)
        with app.read() as repos:
            quote = QuoteService(repos).quote_file(path)
        return emit_payload(ctx, quote.to_dict(), title="quote")


__all__ = ["register_tariff_quote"]
