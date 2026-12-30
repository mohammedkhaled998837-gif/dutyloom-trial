"""Payment plans: splitting an unpaid balance over dated instalments.

Split out of the payments module once that file passed 250 lines. The group is the
same one: ``dutyloom payment plan-*``.
"""

from __future__ import annotations

from datetime import date

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.plans import PlanService
from dutyloom.domain.validation import require_day


def _plan_payload(plan: object, today: date) -> dict[str, object]:
    """One plan as both a detail answer and a one-row table."""
    detail = plan.to_dict(today=today)  # type: ignore[attr-defined]
    return {**detail, "plan": detail["id"], "rows": [detail], "schedule": detail["rows"]}


def register_plans(group: click.Group) -> None:
    """Attach the plan commands to the payments group."""
    for command in (
        payment_plan_open,
        payment_plan_show,
        payment_plan_cancel,
        payment_plan_close,
        payment_plan_shift,
        payment_plan_list,
    ):
        group.add_command(command)


@click.command("plan-open")
@click.option("--assessment", "assessment_id", required=True)
@click.option("--instalments", type=int, required=True, help="How many parts to split into.")
@click.option("--first-due", required=True, help="ISO date of the first instalment.")
@click.option("--interval-days", type=int, default=30, show_default=True)
@click.option("--dry-run", is_flag=True, help="Open the plan and undo it, so the report is real.")
@click.pass_context
def payment_plan_open(
    ctx: click.Context,
    assessment_id: str,
    instalments: int,
    first_due: str,
    interval_days: int,
    dry_run: bool,
) -> int:
    """Split an assessment's unpaid balance over dated instalments."""
    app = app_of(ctx)
    due = require_day(first_due, field="first-due")
    with app.write() as repos:
        plan = plan_or_apply(
            repos,
            dry_run,
            lambda: PlanService(repos).open_plan(
                assessment_id, count=instalments, first_due=due, interval_days=interval_days
            ),
        )
    payload = _plan_payload(plan, due)
    return emit_payload(ctx, payload, title="payment plan")


@click.command("plan-show")
@click.option("--plan", "plan_id", required=True)
@click.pass_context
def payment_plan_show(ctx: click.Context, plan_id: str) -> int:
    """Show a plan, its instalments and what is overdue."""
    app = app_of(ctx)
    with app.read() as repos:
        plan = repos.plans.get(plan_id)
        today = repos.today()
    return emit_payload(ctx, _plan_payload(plan, today), title="plan")


@click.command("plan-cancel")
@click.option("--plan", "plan_id", required=True)
@click.option("--reason", required=True, help="Why the agreement was called off.")
@click.option("--dry-run", is_flag=True, help="Call it off and undo it, so the report is real.")
@click.pass_context
def payment_plan_cancel(ctx: click.Context, plan_id: str, reason: str, dry_run: bool) -> int:
    """Call a payment agreement off, keeping what was already paid."""
    app = app_of(ctx)
    with app.write() as repos:
        plan, today = plan_or_apply(
            repos,
            dry_run,
            lambda: (PlanService(repos).cancel_plan(plan_id, reason=reason), repos.today()),
        )
    payload = _plan_payload(plan, today)
    return emit_payload(ctx, payload, title="plan")


@click.command("plan-close")
@click.option("--plan", "plan_id", required=True)
@click.option("--dry-run", is_flag=True, help="Close it and undo it, so the report is real.")
@click.pass_context
def payment_plan_close(ctx: click.Context, plan_id: str, dry_run: bool) -> int:
    """Close a plan whose every instalment is paid."""
    app = app_of(ctx)
    with app.write() as repos:
        plan, today = plan_or_apply(
            repos, dry_run, lambda: (PlanService(repos).close_plan(plan_id), repos.today())
        )
    payload = _plan_payload(plan, today)
    return emit_payload(ctx, payload, title="plan")


@click.command("plan-shift")
@click.option("--plan", "plan_id", required=True)
@click.option("--days", type=int, required=True, help="How far to move every unpaid instalment.")
@click.option("--reason", required=True, help="Why the time was granted.")
@click.option(
    "--from",
    "from_sequence",
    type=int,
    default=None,
    help="Move only the instalments from this part onward.",
)
@click.option("--dry-run", is_flag=True, help="Shift the dates and undo it, so the report is real.")
@click.pass_context
def payment_plan_shift(
    ctx: click.Context,
    plan_id: str,
    days: int,
    reason: str,
    from_sequence: int | None,
    dry_run: bool,
) -> int:
    """Move every instalment still owing by the same number of days."""
    app = app_of(ctx)
    with app.write() as repos:
        plan, today = plan_or_apply(
            repos,
            dry_run,
            lambda: (
                PlanService(repos).shift_plan(plan_id, days=days, reason=reason, from_sequence=from_sequence),
                repos.today(),
            ),
        )
    payload = _plan_payload(plan, today)
    return emit_payload(ctx, payload, title="plan")


@click.command("plan-list")
@click.option("--finished", is_flag=True, help="The closed and cancelled plans instead.")
@click.option("--overdue", is_flag=True, help="Only plans with an instalment past its date.")
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def payment_plan_list(ctx: click.Context, finished: bool, overdue: bool, limit: int) -> int:
    """Every plan that still has an instalment owing, or the ones that ended."""
    app = app_of(ctx)
    with app.read() as repos:
        today = repos.today()
        plans = repos.plans.finished(limit=limit) if finished else repos.plans.all_open()
        if overdue:
            plans = [plan for plan in plans if plan.overdue(today)]
        rows = [plan.to_dict(today=today) for plan in plans]
    return emit_payload(ctx, {"rows": rows, "plans": len(rows)}, title="plans")
