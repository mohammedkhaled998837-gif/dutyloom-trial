"""``dutyloom dispute`` commands: charges the client is arguing about."""

from __future__ import annotations

import click

from dutyloom.cli.common import (
    app_of,
    current_assessment,
    emit_payload,
    plan_or_apply,
    require_declaration,
    require_trader,
)
from dutyloom.domain.disputes import DisputeService
from dutyloom.domain.validation import require_code
from dutyloom.money import Money


@click.group(name="dispute")
def disputes_group() -> None:
    """Open, settle and list disputes about a charge."""


@disputes_group.command("open")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="The reason the client gave.")
@click.option("--dry-run", is_flag=True, help="Open the dispute and undo it, so the report is real.")
@click.pass_context
def dispute_open(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Open a dispute on a declaration's current assessment."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        service = DisputeService(repos)
        dispute = plan_or_apply(repos, dry_run, lambda: service.open(assessment.id, reason=reason))
    detail = dispute.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": number}, title="dispute")


@disputes_group.command("settle")
@click.option("--dispute", "dispute_id", required=True)
@click.option("--resolution", required=True, help="What settled it.")
@click.option("--withdrawn", is_flag=True, help="The client withdrew the argument.")
@click.option("--refund", default=None, help="Amount to give back, when the client was right.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Settle the dispute and undo it, so the report describes the real effect.",
)
@click.pass_context
def dispute_settle(
    ctx: click.Context,
    dispute_id: str,
    resolution: str,
    withdrawn: bool,
    refund: str | None,
    dry_run: bool,
) -> int:
    """Close a dispute, resolved or withdrawn, with the words that closed it."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DisputeService(repos)
        dispute, claim = plan_or_apply(
            repos,
            dry_run,
            lambda: service.settle(
                dispute_id,
                resolution=resolution,
                withdrawn=withdrawn,
                refund=Money.parse(refund) if refund else None,
            ),
        )
    detail = dispute.to_dict()
    detail["dry_run"] = dry_run
    payload = {"rows": [detail], "refund": claim.id if claim else None}
    return emit_payload(ctx, payload, title="dispute")


@disputes_group.command("show")
@click.option("--dispute", "dispute_id", required=True)
@click.pass_context
def dispute_show(ctx: click.Context, dispute_id: str) -> int:
    """One dispute, with the charge behind it and any refund that came out of it."""
    app = app_of(ctx)
    with app.read() as repos:
        file = DisputeService(repos).file_for(dispute_id)
    detail = file.to_dict()
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="dispute")


@disputes_group.command("note")
@click.option("--dispute", "dispute_id", required=True)
@click.option("--text", "note", required=True, help="What was said, and by whom.")
@click.option("--dry-run", is_flag=True, help="Record the note and undo it, so the report is real.")
@click.pass_context
def dispute_note(ctx: click.Context, dispute_id: str, note: str, dry_run: bool) -> int:
    """Record something said about an open dispute: a letter, an answer, a sample."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DisputeService(repos)
        recorded = plan_or_apply(repos, dry_run, lambda: service.add_note(dispute_id, note=note))
    detail = recorded.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "note": recorded.id, "rows": [detail]}, title="dispute note")


@disputes_group.command("trail")
@click.option("--dispute", "dispute_id", required=True)
@click.pass_context
def dispute_trail(ctx: click.Context, dispute_id: str) -> int:
    """The whole argument: how it opened, what was said, and how it ended."""
    app = app_of(ctx)
    with app.read() as repos:
        trail = DisputeService(repos).trail(dispute_id)
    return emit_payload(ctx, trail, title="dispute trail")


@disputes_group.command("reopen")
@click.option("--dispute", "dispute_id", required=True)
@click.option("--reason", required=True, help="Why the client came back to it.")
@click.option("--dry-run", is_flag=True, help="Reopen the dispute and undo it, so the report is real.")
@click.pass_context
def dispute_reopen(ctx: click.Context, dispute_id: str, reason: str, dry_run: bool) -> int:
    """Put a closed dispute back on the desk when the client returns to it."""
    app = app_of(ctx)
    with app.write() as repos:
        service = DisputeService(repos)
        dispute = plan_or_apply(repos, dry_run, lambda: service.reopen(dispute_id, reason=reason))
    detail = dispute.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "dispute": dispute.id, "rows": [detail]}, title="dispute")


@disputes_group.command("list")
@click.option("--trader", "trader_code", default=None)
@click.option("--all", "include_settled", is_flag=True, help="Include the settled ones too.")
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def dispute_list(ctx: click.Context, trader_code: str | None, include_settled: bool, limit: int) -> int:
    """Disputes with their declarations and how long they have been open."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
        rows = DisputeService(repos).listing(trader_id=trader_id, open_only=not include_settled, limit=limit)
    return emit_payload(ctx, {"rows": rows, "open": len(rows)}, title="disputes")


__all__ = ["disputes_group"]
