"""``dutyloom report certificate-register``: what each preference certificate carried.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit, require_trader
from dutyloom.clock import parse_bound
from dutyloom.domain.validation import require_code
from dutyloom.reports import certificate_register


def register_report_certificates(group: click.Group) -> None:
    """Add the certificate-register report to the reports group."""

    @group.command("certificate-register")
    @click.option("--trader", "trader_code", default=None)
    @click.option("--since", "since_text", default=None, help="Lodged on or after this instant.")
    @click.option("--until", "until_text", default=None, help=WINDOW_END_HELP)
    @click.option("--limit", type=int, default=2000, show_default=True, help="How many files to read.")
    @click.pass_context
    def report_certificate_register(
        ctx: click.Context,
        trader_code: str | None,
        since_text: str | None,
        until_text: str | None,
        limit: int,
    ) -> int:
        """Every preference certificate claimed on, and the claims with none."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            trader_id = None
            if trader_code:
                trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
            register = certificate_register.build(
                repos,
                since=parse_bound(since_text, repos.session.timezone) if since_text else None,
                until=parse_bound(until_text, repos.session.timezone, upper=True) if until_text else None,
                trader_id=trader_id,
                limit=limit,
            )
        return emit_payload(ctx, register.to_dict(), title="certificate register")


__all__ = ["register_report_certificates"]
