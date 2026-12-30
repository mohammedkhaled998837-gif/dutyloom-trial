"""``dutyloom quota`` commands: quantity-limited reduced rates."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.quotas import QuotaService
from dutyloom.domain.validation import require_code, require_day, require_period
from dutyloom.quantity import Quantity
from dutyloom.rates import Rate
from dutyloom.spec.enums import QuotaState
from dutyloom.spec.programs import QuotaDraft
from dutyloom.store.quotas_repo import QuotaFilter


@click.group(name="quota")
def quotas_group() -> None:
    """Open and inspect tariff quotas."""


@quotas_group.command("open")
@click.option("--heading", required=True, help="Heading code the quota applies to.")
@click.option("--limit", "limit_quantity", required=True, help="Quantity the quota allows.")
@click.option("--rate", required=True, help="In-quota rate, e.g. 2%.")
@click.option("--from", "period_start", required=True, help="First day of the period.")
@click.option("--to", "period_end", required=True, help="Last day of the period.")
@click.option("--program", "program_code", default=None, help="Program the quota belongs to.")
@click.option("--dry-run", is_flag=True, help="Open the quota and undo it, so the report is real.")
@click.pass_context
def quota_open(
    ctx: click.Context,
    heading: str,
    limit_quantity: str,
    rate: str,
    period_start: str,
    period_end: str,
    program_code: str | None,
    dry_run: bool,
) -> int:
    """Open a quota for a heading over a period."""
    app = app_of(ctx)
    with app.write() as repos:
        target = repos.tariff.require_by_code(require_code(heading, field="heading code"))
        program_id = None
        if program_code:
            program = repos.programs.require_by_code(require_code(program_code))
            program_id = program.id
        draft = QuotaDraft(
            heading_id=target.id,
            period=require_period(period_start, period_end),
            limit_quantity=Quantity.parse(limit_quantity),
            in_quota_rate=Rate.parse(rate),
            program_id=program_id,
        )
        quota = plan_or_apply(repos, dry_run, lambda: repos.quotas.create(draft))
    detail = quota.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "quota": quota.id}, title="quota")


@quotas_group.command("show")
@click.option("--quota", "quota_id", required=True)
@click.pass_context
def quota_show(ctx: click.Context, quota_id: str) -> int:
    """One quota with its heading, its room and the days it has left."""
    app = app_of(ctx)
    with app.read() as repos:
        file = QuotaService(repos).file_for(quota_id)
    detail = file.to_dict()
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="quota")


@quotas_group.command("extend")
@click.option("--quota", "quota_id", required=True)
@click.option("--to", "valid_to", required=True, help="The new last day the authority set.")
@click.option("--dry-run", is_flag=True, help="Extend the quota and undo it, so the report is real.")
@click.pass_context
def quota_extend(ctx: click.Context, quota_id: str, valid_to: str, dry_run: bool) -> int:
    """Move a quota's last day forward when the authority extends it."""
    app = app_of(ctx)
    with app.write() as repos:
        service = QuotaService(repos)
        file = plan_or_apply(repos, dry_run, lambda: service.extend(quota_id, valid_to=valid_to))
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "quota": file.quota.id, "rows": [detail]}, title="quota")


@quotas_group.command("list")
@click.option("--heading", "heading_code", default=None)
@click.option("--state", type=click.Choice([state.value for state in QuotaState]), default=None)
@click.option("--program", "program_code", default=None)
@click.option("--on-day", default=None, help="Only quotas covering this ISO date.")
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def quota_list(
    ctx: click.Context,
    heading_code: str | None,
    state: str | None,
    program_code: str | None,
    on_day: str | None,
    limit: int,
) -> int:
    """List quotas with their remaining quantity."""
    app = app_of(ctx)
    with app.read() as repos:
        heading_id = None
        if heading_code:
            heading = repos.tariff.require_by_code(require_code(heading_code, field="heading code"))
            heading_id = heading.id
        program_id = None
        if program_code:
            found = repos.programs.require_by_code(require_code(program_code, field="program code"))
            program_id = found.id
        day = None
        if on_day:
            day = require_day(on_day, field="on-day")
        rows = repos.quotas.all(
            QuotaFilter(
                heading_id=heading_id,
                program_id=program_id,
                state=QuotaState.parse(state, field="quota state") if state else None,
                on_day=day,
                limit=limit,
            )
        )
    return emit_payload(
        ctx, {"rows": [quota.to_dict() for quota in rows], "count": len(rows)}, title="quotas"
    )


@quotas_group.command("close")
@click.argument("quota_id")
@click.option("--dry-run", is_flag=True, help="Close the quota and undo it, so the report is real.")
@click.pass_context
def quota_close(ctx: click.Context, quota_id: str, dry_run: bool) -> int:
    """Close a quota so no further lines can use it."""
    app = app_of(ctx)
    with app.write() as repos:
        quota = plan_or_apply(repos, dry_run, lambda: repos.quotas.close(quota_id))
    detail = quota.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "quota": quota.id}, title="quota")


@quotas_group.command("release")
@click.option("--quota", "quota_id", required=True)
@click.option("--quantity", required=True, help="How much room to hand back.")
@click.option("--reason", required=True, help="Why the consumption is being given back.")
@click.option("--dry-run", is_flag=True, help="Release the room and undo it, so the report is real.")
@click.pass_context
def quota_release(ctx: click.Context, quota_id: str, quantity: str, reason: str, dry_run: bool) -> int:
    """Hand quota room back when the consumption behind it was wrong."""
    app = app_of(ctx)
    with app.write() as repos:
        service = QuotaService(repos)
        file = plan_or_apply(
            repos, dry_run, lambda: service.release(quota_id, quantity=quantity, reason=reason)
        )
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "quota": file.quota.id, "rows": [detail]}, title="quota released")


@quotas_group.command("reopen")
@click.option("--quota", "quota_id", required=True)
@click.option("--reason", required=True, help="Why the quota is being opened again.")
@click.option("--dry-run", is_flag=True, help="Reopen the quota and undo it, so the report is real.")
@click.pass_context
def quota_reopen(ctx: click.Context, quota_id: str, reason: str, dry_run: bool) -> int:
    """Open a closed quota again when it was shut by mistake."""
    app = app_of(ctx)
    with app.write() as repos:
        service = QuotaService(repos)
        file = plan_or_apply(repos, dry_run, lambda: service.reopen(quota_id, reason=reason))
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "quota": file.quota.id, "rows": [detail]}, title="quota reopened")


@quotas_group.command("usage")
@click.option("--quota", "quota_id", required=True)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def quota_usage(ctx: click.Context, quota_id: str, limit: int) -> int:
    """One quota with the declarations that took room off it."""
    app = app_of(ctx)
    with app.read() as repos:
        payload = QuotaService(repos).usage(quota_id, limit=limit)
    return emit_payload(ctx, {**payload, "quota": quota_id}, title="quota usage")
