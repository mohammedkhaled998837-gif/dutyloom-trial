"""``dutyloom payment credit-refund``: money held that no charge ever claimed.

Its own module because the payments module is at the size a reviewer can hold. Giving money back
is a real transfer out of the account, so it offers a plan like every other write.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.payments import payments_group
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_trader
from dutyloom.clock import parse_instant
from dutyloom.domain.credit_refunds import CreditRefundService
from dutyloom.domain.validation import require_code
from dutyloom.money import Money


@payments_group.command("credit-refund")
@click.option("--trader", "trader_code", required=True)
@click.option("--amount", required=True, help="How much of the held money goes back.")
@click.option("--reason", required=True, help="Why this money is being returned.")
@click.option("--received-at", "paid_at", required=True, help="ISO-8601 instant with an offset.")
@click.option("--reference", default=None, help="Bank reference for the transfer out.")
@click.option("--dry-run", is_flag=True, help="Give the money back and undo it, so the report is real.")
@click.pass_context
def payment_credit_refund(
    ctx: click.Context,
    trader_code: str,
    amount: str,
    reason: str,
    paid_at: str,
    reference: str | None,
    dry_run: bool,
) -> int:
    """Give back money the broker is holding that no charge ever claimed."""
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(trader_code, field="trader code"))
        service = CreditRefundService(repos)
        refund = plan_or_apply(
            repos,
            dry_run,
            lambda: service.refund(
                trader.id,
                amount=Money.parse(amount),
                reason=reason,
                paid_at=parse_instant(paid_at),
                reference=reference,
            ),
        )
    row = refund.to_dict()
    row["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [row]}, title="credit refund")


__all__ = ["payment_credit_refund"]
