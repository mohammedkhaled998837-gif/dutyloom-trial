"""``dutyloom payment unallocate``: take money off a charge it was not meant to settle.

Its own module because the payments module is at the size a reviewer can hold: this is one
command with its own rules rather than another line on that page.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.payment_unallocation import PaymentUnallocation


def register_payment_unallocate(group: click.Group) -> None:
    """Add the unallocate command to the payments group."""

    @group.command("unallocate")
    @click.option("--payment", "payment_id", required=True, help="The payment to correct.")
    @click.option("--declaration", "declaration_number", default=None, help="The charge it wrongly paid.")
    @click.option("--allocation", "allocation_id", default=None, help="Or the allocation id itself.")
    @click.option("--reason", required=True, help="Why the money was on the wrong charge.")
    @click.option(
        "--dry-run",
        is_flag=True,
        help="Run the correction and undo it, so the report describes the real effect.",
    )
    @click.pass_context
    def payment_unallocate(
        ctx: click.Context,
        payment_id: str,
        declaration_number: str | None,
        allocation_id: str | None,
        reason: str,
        dry_run: bool,
    ) -> int:
        """Remove one allocation and leave the money unapplied on the payment."""
        app = app_of(ctx)
        with app.write() as repos:
            service = PaymentUnallocation(repos)
            result = plan_or_apply(
                repos,
                dry_run,
                lambda: service.unallocate(
                    payment_id=payment_id,
                    reason=reason,
                    allocation_id=allocation_id,
                    declaration_number=declaration_number,
                ),
            )
        payload = result.to_dict()
        return emit_payload(ctx, payload, title="payment unallocated")


__all__ = ["register_payment_unallocate"]
