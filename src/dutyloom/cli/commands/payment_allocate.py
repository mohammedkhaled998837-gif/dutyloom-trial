"""``dutyloom payment allocate``: spreading a receipt across the charges it answers.

Its own module because the payments module is at the size a reviewer can hold, and this command
now carries the plan as well as the write.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.payments import PaymentService
from dutyloom.money import Money


def register_payment_allocate(group: click.Group) -> None:
    """Add the allocate command to the payments group."""

    @group.command("allocate")
    @click.option("--payment", "payment_id", required=True)
    @click.option("--dry-run", is_flag=True, help="Show what would be settled, and write nothing.")
    @click.option("--max", "max_amount", default=None, help="Apply at most this much, keeping the rest.")
    @click.pass_context
    def payment_allocate(ctx: click.Context, payment_id: str, dry_run: bool, max_amount: str | None) -> int:
        """Spread a payment's unallocated money across the trader's charges, oldest first."""
        app = app_of(ctx)
        cap = None if max_amount is None else Money.parse(max_amount)
        if dry_run:
            with app.write() as repos:
                plan = PaymentService(repos).plan_credit(payment_id, max_amount=cap)
            payload = plan.to_dict()
            payload["rows"] = [allocation.to_dict() for allocation in plan.allocations]
            payload["dry_run"] = True
            return emit_payload(ctx, payload, title="allocation plan")
        with app.write() as repos:
            service = PaymentService(repos)
            if cap is not None and cap.cents <= 0:
                raise click.BadParameter("must be more than nothing", param_hint="--max")
            result = service.allocate_credit(payment_id, max_amount=cap)
        payload = result.to_dict()
        payload["rows"] = [allocation.to_dict() for allocation in result.allocations]
        return emit_payload(ctx, payload, title="payment allocated")


__all__ = ["register_payment_allocate"]
