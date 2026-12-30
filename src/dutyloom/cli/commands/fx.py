"""``dutyloom fx`` commands: exchange rates into USD."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.clock import parse_instant
from dutyloom.rates import parse_rate_micro


@click.group(name="fx")
def fx_group() -> None:
    """Record and inspect exchange rates."""


@fx_group.command("record")
@click.option("--currency", required=True, help="Three-letter currency code.")
@click.option("--rate", "rate", required=True, help="Units of USD per one unit, e.g. 0.92.")
@click.option("--effective-from", required=True, help="ISO-8601 instant with an offset.")
@click.option("--source", default=None, help="Where the rate came from.")
@click.option("--dry-run", is_flag=True, help="Record the rate and undo it, so the report is real.")
@click.pass_context
def fx_record(
    ctx: click.Context,
    currency: str,
    rate: str,
    effective_from: str,
    source: str | None,
    dry_run: bool,
) -> int:
    """Record a rate that applies from an instant."""
    app = app_of(ctx)
    rate_micro = parse_rate_micro(rate)
    with app.write() as repos:
        recorded = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.fx.record(currency, rate_micro, parse_instant(effective_from), source=source),
        )
    detail = recorded.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "currency": recorded.currency}, title="exchange rate")


@fx_group.command("list")
@click.option("--currency", default=None)
@click.option("--limit", type=int, default=20, show_default=True)
@click.pass_context
def fx_list(ctx: click.Context, currency: str | None, limit: int) -> int:
    """List recorded rates, newest first."""
    app = app_of(ctx)
    with app.read() as repos:
        rows = repos.fx.all(currency, limit=limit)
    return emit_payload(
        ctx, {"rows": [rate.to_dict() for rate in rows], "count": len(rows)}, title="exchange rates"
    )


@fx_group.command("show")
@click.option("--currency", required=True)
@click.option("--at", "at", required=True, help="ISO-8601 instant with an offset.")
@click.pass_context
def fx_show(ctx: click.Context, currency: str, at: str) -> int:
    """Show the rate that applies at an instant."""
    app = app_of(ctx)
    with app.read() as repos:
        rate = repos.fx.effective(currency, parse_instant(at))
    return emit_payload(ctx, {"rows": [rate.to_dict()], "currency": rate.currency}, title="exchange rate")
