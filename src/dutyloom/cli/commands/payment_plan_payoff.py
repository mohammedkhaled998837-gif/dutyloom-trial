"""``dutyloom payment plan-payoff``: settling a plan in one go.

Its own module because the plans module is at the size a reviewer can hold; this
command is one screen and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.plans import PlanService


def register_plan_payoff(group: click.Group) -> None:
    """Attach the payoff command to the payments group."""
    group.add_command(_plan_payoff())


def _plan_payoff() -> click.Command:
    @click.command("plan-payoff")
    @click.option("--plan", "plan_id", required=True)
    @click.option("--payment", "payment_id", required=True)
    @click.option("--dry-run", is_flag=True, help="Pay it off and undo it, so the report is real.")
    @click.pass_context
    def payment_plan_payoff(ctx: click.Context, plan_id: str, payment_id: str, dry_run: bool) -> int:
        """Settle every instalment still owing from one payment."""
        app = app_of(ctx)
        with app.write() as repos:
            (paid, plan), today = plan_or_apply(
                repos,
                dry_run,
                lambda: (PlanService(repos).pay_off(plan_id, payment_id=payment_id), repos.today()),
            )
        return emit_payload(
            ctx,
            {
                "rows": [instalment.to_dict() for instalment in paid],
                "paid": len(paid),
                "plan": plan.to_dict(today=today),
            },
            title="plan paid off",
        )

    return payment_plan_payoff
