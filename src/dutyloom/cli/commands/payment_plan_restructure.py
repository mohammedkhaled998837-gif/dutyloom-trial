"""``dutyloom payment plan-replace``: renegotiating an agreement in one act.

A renegotiation is two things that must not be half done - the old schedule stops and a new one
starts - so the command lives beside the plans it replaces rather than inside the file that already
carries seven of them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.payment_plans import _plan_payload
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.plans import PlanService
from dutyloom.domain.validation import require_day


def register_plan_restructure(group: click.Group) -> None:
    """Attach the renegotiation command to the payment group."""
    group.add_command(payment_plan_replace)


@click.command("plan-replace")
@click.option("--plan", "plan_id", required=True)
@click.option("--instalments", type=int, required=True, help="How many parts the new plan has.")
@click.option("--first-due", required=True, help="ISO date of the first new instalment.")
@click.option("--interval-days", type=int, default=30, show_default=True)
@click.option("--reason", required=True, help="Why the agreement was renegotiated.")
@click.option("--dry-run", is_flag=True, help="Replace the plan and undo it, so the report is real.")
@click.pass_context
def payment_plan_replace(
    ctx: click.Context,
    plan_id: str,
    instalments: int,
    first_due: str,
    interval_days: int,
    reason: str,
    dry_run: bool,
) -> int:
    """Call a plan off and put the same balance on a new schedule."""
    app = app_of(ctx)
    due = require_day(first_due, field="first-due")
    with app.write() as repos:
        plan, today = plan_or_apply(
            repos,
            dry_run,
            lambda: (
                PlanService(repos).replace_plan(
                    plan_id,
                    count=instalments,
                    first_due=due,
                    interval_days=interval_days,
                    reason=reason,
                ),
                repos.today(),
            ),
        )
    payload = _plan_payload(plan, today)
    return emit_payload(ctx, payload, title="plan")


__all__ = ["payment_plan_replace", "register_plan_restructure"]
