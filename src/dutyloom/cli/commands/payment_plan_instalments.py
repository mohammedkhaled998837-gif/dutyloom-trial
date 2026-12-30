"""Payment plans: paying, moving and amending one instalment.

Split from the plan commands because these three move money inside a plan rather than open, close
or list one. The group is the same one: ``dutyloom payment plan-*``.
"""

from __future__ import annotations

from datetime import date

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.plans import PlanService
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.money import Money


def register_plan_instalments(group: click.Group) -> None:
    """Attach the instalment commands to the payments group."""
    for command in (payment_plan_pay, payment_plan_move, payment_plan_amend):
        group.add_command(command)


@click.command("plan-pay")
@click.option("--plan", "plan_id", required=True)
@click.option("--instalment", "sequence", type=int, default=None, help="Which part to pay.")
@click.option("--next", "next_due", is_flag=True, help="Pay the first part still owing.")
@click.option("--payment", "payment_id", required=True)
@click.option("--amount", required=True)
@click.option("--dry-run", is_flag=True, help="Pay the instalment and undo it, so the report is real.")
@click.pass_context
def payment_plan_pay(
    ctx: click.Context,
    plan_id: str,
    sequence: int | None,
    next_due: bool,
    payment_id: str,
    amount: str,
    dry_run: bool,
) -> int:
    """Pay one instalment, in full or in part, from money already recorded."""
    if (sequence is None) == (not next_due):
        raise DutyloomError(
            ErrorCode.INVALID_INPUT,
            "give either --instalment or --next",
            details={"plan": plan_id},
        )
    app = app_of(ctx)
    with app.write() as repos:
        target = sequence
        if target is None:
            target = repos.plans.get(plan_id).require_next_due().sequence
        (instalment, plan), today = plan_or_apply(
            repos,
            dry_run,
            lambda: (
                PlanService(repos).pay_instalment(
                    plan_id, sequence=target, payment_id=payment_id, amount=Money.parse(amount)
                ),
                repos.today(),
            ),
        )
    row = instalment.to_dict()
    row["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [row], "plan": plan.to_dict(today=today)}, title="instalment")


@click.command("plan-move")
@click.option("--plan", "plan_id", required=True)
@click.option("--instalment", "sequence", type=int, required=True)
@click.option("--due-on", "due_on", required=True, help="The new date, as YYYY-MM-DD.")
@click.option("--reason", required=True, help="Why the instalment moved.")
@click.option("--dry-run", is_flag=True, help="Move it and undo it, so the report is real.")
@click.pass_context
def payment_plan_move(
    ctx: click.Context, plan_id: str, sequence: int, due_on: str, reason: str, dry_run: bool
) -> int:
    """Move one unpaid instalment to another date, keeping the amount."""
    app = app_of(ctx)
    with app.write() as repos:
        (instalment, plan), today = plan_or_apply(
            repos,
            dry_run,
            lambda: (
                PlanService(repos).move_instalment(
                    plan_id,
                    sequence=sequence,
                    due_on=date.fromisoformat(due_on),
                    reason=reason,
                ),
                repos.today(),
            ),
        )
    row = instalment.to_dict()
    row["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [row], "plan": plan.to_dict(today=today)}, title="instalment")


@click.command("plan-amend")
@click.option("--plan", "plan_id", required=True)
@click.option("--instalment", "sequence", type=int, required=True)
@click.option("--amount", required=True, help="What this instalment should be worth.")
@click.option("--reason", required=True, help="Why the amounts are being moved.")
@click.option("--dry-run", is_flag=True, help="Move the money and undo it, so the report is real.")
@click.pass_context
def payment_plan_amend(
    ctx: click.Context, plan_id: str, sequence: int, amount: str, reason: str, dry_run: bool
) -> int:
    """Move money between two unpaid instalments, so the plan still adds up."""
    app = app_of(ctx)
    with app.write() as repos:
        (instalment, plan), today = plan_or_apply(
            repos,
            dry_run,
            lambda: (
                PlanService(repos).amend_instalment(
                    plan_id,
                    sequence=sequence,
                    amount=Money.parse(amount),
                    reason=reason,
                ),
                repos.today(),
            ),
        )
    row = instalment.to_dict()
    row["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [row], "plan": plan.to_dict(today=today)}, title="instalment")


__all__ = [
    "payment_plan_amend",
    "payment_plan_move",
    "payment_plan_pay",
    "register_plan_instalments",
]
