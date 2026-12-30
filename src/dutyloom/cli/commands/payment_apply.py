"""``dutyloom payment apply``: putting a named amount on a named charge.

Its own module because the payments module is at the size a reviewer can hold, and this command
now names the charge by its declaration number as well as by its assessment id.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, current_assessment, emit_payload, require_declaration
from dutyloom.domain.context import Repos
from dutyloom.domain.payments import PaymentService
from dutyloom.money import Money


def register_payment_apply(group: click.Group) -> None:
    """Add the apply command to the payments group."""

    @group.command("apply")
    @click.option("--payment", "payment_id", required=True)
    @click.option("--assessment", "assessment_id", default=None, help="The charge, by id.")
    @click.option("--declaration", "declaration_number", default=None, help="Or by declaration number.")
    @click.option("--amount", required=True)
    @click.option("--dry-run", is_flag=True, help="Show the balances it would leave, and write nothing.")
    @click.pass_context
    def payment_apply(
        ctx: click.Context,
        payment_id: str,
        assessment_id: str | None,
        declaration_number: str | None,
        amount: str,
        dry_run: bool,
    ) -> int:
        """Apply part of a recorded payment to one assessment."""
        if (assessment_id is None) == (declaration_number is None):
            raise click.BadParameter(
                "name the charge with --assessment or --declaration, not both",
                param_hint="--declaration",
            )
        app = app_of(ctx)
        money = Money.parse(amount)
        if dry_run:
            with app.write() as repos:
                target = _assessment_id(repos, assessment_id, declaration_number)
                payload = PaymentService(repos).plan_apply(payment_id, target, money)
            return emit_payload(ctx, payload, title="allocation preview")
        with app.write() as repos:
            target = _assessment_id(repos, assessment_id, declaration_number)
            allocation = PaymentService(repos).apply_to_assessment(payment_id, target, money)
        return emit_payload(
            ctx, {"rows": [allocation.to_dict()], "allocation": allocation.id}, title="allocation"
        )


def _assessment_id(repos: Repos, assessment_id: str | None, number: str | None) -> str:
    """The charge the caller named, whichever way they named it."""
    if assessment_id is not None:
        return assessment_id
    declaration = require_declaration(repos, number or "")
    return str(current_assessment(repos, declaration).id)


__all__ = ["register_payment_apply"]
