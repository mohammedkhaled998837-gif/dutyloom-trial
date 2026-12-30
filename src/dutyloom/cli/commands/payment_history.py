"""``dutyloom payment history``: where one payment's money went, in order.

Its own module because the payments module is at the size a reviewer can hold: this
command is one screen and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.payments import payments_group
from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.payments import PaymentService


@payments_group.command("history")
@click.option("--payment", "payment_id", required=True)
@click.option("--limit", type=int, default=200, show_default=True)
@click.pass_context
def payment_history(ctx: click.Context, payment_id: str, limit: int) -> int:
    """Everything that happened to one payment, oldest first."""
    app = app_of(ctx)
    with app.read() as repos:
        payload = PaymentService(repos).history(payment_id, limit=limit)
    return emit_payload(ctx, {**payload, "rows": payload["events"]}, title="payment history")


@payments_group.command("paid-by")
@click.option("--assessment", "assessment_id", required=True)
@click.pass_context
def payment_paid_by(ctx: click.Context, assessment_id: str) -> int:
    """Which payments covered one charge."""
    app = app_of(ctx)
    with app.read() as repos:
        payload = PaymentService(repos).paid_by(assessment_id)
    return emit_payload(ctx, payload, title="payments on a charge")


__all__ = ["payment_history", "payment_paid_by"]
