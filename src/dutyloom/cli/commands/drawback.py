"""``dutyloom drawback`` commands: claiming duty back on re-export."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_partial, emit_payload, plan_or_apply
from dutyloom.domain.drawback import DrawbackService
from dutyloom.spec.enums import DrawbackState


@click.group(name="drawback")
def drawback_group() -> None:
    """Open drawback claims and move them through approval."""


@drawback_group.command("open")
@click.option("--assessment", "assessment_id", required=True)
@click.option("--export-reference", default=None, help="Reference of the re-export.")
@click.option("--dry-run", is_flag=True, help="Open the claim and undo it, so the report is real.")
@click.pass_context
def drawback_open(ctx: click.Context, assessment_id: str, export_reference: str | None, dry_run: bool) -> int:
    """Open a claim against a paid assessment."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DrawbackService(repos)
        claim = plan_or_apply(
            repos,
            dry_run,
            lambda: service.open_claim(assessment_id, export_reference=export_reference),
        )
    return emit_payload(ctx, _claim_payload(claim, dry_run), title="drawback claim")


@drawback_group.command("submit")
@click.option("--claim", "claim_id", required=True)
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_submit(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Submit a draft claim."""
    return _transition(ctx, claim_id, DrawbackState.SUBMITTED, dry_run)


@drawback_group.command("approve")
@click.option("--claim", "claim_id", required=True)
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_approve(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Approve a submitted claim."""
    return _transition(ctx, claim_id, DrawbackState.APPROVED, dry_run)


@drawback_group.command("reject")
@click.option("--claim", "claim_id", required=True)
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_reject(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Reject a claim that does not qualify."""
    return _transition(ctx, claim_id, DrawbackState.REJECTED, dry_run)


@drawback_group.command("pay")
@click.option("--claim", "claim_id", required=True)
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_pay(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Mark an approved claim as paid out, and put the money on the trader's account."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DrawbackService(repos)
        claim = plan_or_apply(repos, dry_run, lambda: service.pay(claim_id))
    return emit_payload(ctx, _claim_payload(claim, dry_run), title="drawback claim")


@drawback_group.command("amend")
@click.option("--claim", "claim_id", required=True)
@click.option("--export-reference", required=True, help="The reference on the export document.")
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_amend(ctx: click.Context, claim_id: str, export_reference: str, dry_run: bool) -> int:
    """Correct the re-export reference on a claim that is still waiting on a decision."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DrawbackService(repos)
        claim = plan_or_apply(
            repos, dry_run, lambda: service.amend_export_reference(claim_id, export_reference)
        )
    return emit_payload(ctx, _claim_payload(claim, dry_run), title="drawback claim")


@drawback_group.command("withdraw")
@click.option("--claim", "claim_id", required=True)
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_withdraw(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Take a claim back before it is decided."""
    return _transition(ctx, claim_id, DrawbackState.WITHDRAWN, dry_run)


@drawback_group.command("reopen")
@click.option("--claim", "claim_id", required=True)
@click.option("--dry-run", is_flag=True, help="Make the move and undo it, so the report is real.")
@click.pass_context
def drawback_reopen(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Put a withdrawn claim back in the queue as a draft."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DrawbackService(repos)
        claim = plan_or_apply(repos, dry_run, lambda: service.reopen(claim_id))
    return emit_payload(ctx, _claim_payload(claim, dry_run), title="drawback reopened")


@drawback_group.command("show")
@click.option("--claim", "claim_id", required=True, help="The claim to inspect.")
@click.option(
    "--check",
    "check_only",
    is_flag=True,
    help="Answer only whether the claim can still be filed, exit 1 when it cannot.",
)
@click.pass_context
def drawback_show(ctx: click.Context, claim_id: str, check_only: bool) -> int:
    """One claim, with the checks that decide whether it can still be filed."""
    app = app_of(ctx)
    with app.read() as repos:
        file = DrawbackService(repos).file_for(claim_id)
    if check_only:
        payload = {
            "claim": file.claim.id,
            "ready": file.ready,
            "failed": list(file.failed),
            "days_left": file.days_left,
            "rows": [check.to_dict() for check in file.checks],
        }
        if not file.ready:
            return emit_partial(ctx, payload, title="claim checks")
        return emit_payload(ctx, payload, title="claim checks")
    detail = file.to_dict()
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="claim")


@drawback_group.command("list")
@click.option("--state", type=click.Choice([state.value for state in DrawbackState]), default=None)
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def drawback_list(ctx: click.Context, state: str | None, limit: int) -> int:
    """List drawback claims."""
    app = app_of(ctx)
    with app.read() as repos:
        claims = repos.drawback.all(DrawbackState.parse(state, field="state") if state else None, limit=limit)
    return emit_payload(
        ctx, {"rows": [claim.to_dict() for claim in claims], "count": len(claims)}, title="claims"
    )


@drawback_group.command("expiring")
@click.option("--days", type=int, default=14, show_default=True)
@click.pass_context
def drawback_expiring(ctx: click.Context, days: int) -> int:
    """List draft claims whose window closes soon."""
    app = app_of(ctx)
    with app.read() as repos:
        claims = DrawbackService(repos).expiring(days)
    return emit_payload(
        ctx,
        {"rows": [claim.to_dict() for claim in claims], "count": len(claims)},
        title="closing claims",
    )


def _claim_payload(claim: object, dry_run: bool) -> dict[str, object]:
    """One claim as both a detail answer and a one-row table."""
    detail = claim.to_dict()  # type: ignore[attr-defined]
    detail["dry_run"] = dry_run
    return {**detail, "claim": detail["id"], "rows": [detail]}


def _transition(ctx: click.Context, claim_id: str, target: DrawbackState, dry_run: bool) -> int:
    app = app_of(ctx)
    with app.write() as repos:
        service = DrawbackService(repos)
        claim = plan_or_apply(repos, dry_run, lambda: service.transition(claim_id, target))
    return emit_payload(ctx, _claim_payload(claim, dry_run), title="drawback claim")
