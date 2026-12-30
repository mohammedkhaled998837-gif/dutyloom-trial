"""``dutyloom audit``: reading the trail."""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload
from dutyloom.clock import parse_bound
from dutyloom.errors import ExitCode
from dutyloom.io.audit_export import export_audit, verify_audit_export
from dutyloom.reports import audit_summary
from dutyloom.store.audit_repo import AuditFilter


@click.group(name="audit")
def audit_group() -> None:
    """Inspect who changed what."""


@audit_group.command("list")
@click.option("--entity", default=None, help="Entity type, e.g. declaration or payment.")
@click.option("--entity-id", default=None)
@click.option("--actor", default=None)
@click.option("--action", default=None, help="Only this action, e.g. waive or hold.")
@click.option("--since", default=None, help="ISO-8601 instant with an offset.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=100, show_default=True)
@click.option("--offset", type=int, default=0, show_default=True)
@click.pass_context
def audit_list(
    ctx: click.Context,
    entity: str | None,
    entity_id: str | None,
    actor: str | None,
    action: str | None,
    since: str | None,
    until: str | None,
    limit: int,
    offset: int,
) -> int:
    """List audit events, newest first."""
    app = app_of(ctx)
    with app.read() as repos:
        events = repos.audit.all(
            AuditFilter(
                entity=entity,
                entity_id=entity_id,
                actor=actor,
                action=action,
                since=parse_bound(since, repos.session.timezone) if since else None,
                until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
                limit=limit,
                offset=offset,
            )
        )
    return emit_payload(
        ctx, {"rows": [event.to_dict() for event in events], "count": len(events)}, title="audit"
    )


@audit_group.command("export")
@click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--entity", default=None, help="Only events about one entity type.")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=50000, show_default=True)
@click.option("--force", is_flag=True, help="Replace the file if it is already there.")
@click.pass_context
def audit_export_command(
    ctx: click.Context,
    path: Path,
    entity: str | None,
    since: str | None,
    until: str | None,
    limit: int,
    force: bool,
) -> int:
    """Export the audit trail as a hash-chained file an auditor can verify."""
    app = app_of(ctx)
    with app.read() as repos:
        result = export_audit(
            repos,
            path,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
            entity=entity,
            limit=limit,
            force=force,
        )
    return emit_payload(
        ctx,
        {"rows": [result.to_dict()], "path": str(result.path), "root_hash": result.root_hash},
        title="audit export",
    )


@audit_group.command("summary")
@click.option("--since", default=None, help="ISO-8601 instant to start from.")
@click.option("--until", default=None, help=WINDOW_END_HELP)
@click.option("--limit", type=int, default=20, show_default=True, help="Rows per list.")
@click.option(
    "--by-day",
    is_flag=True,
    help="Show the days instead of the actors: what happened, and when.",
)
@click.option(
    "--by-action",
    is_flag=True,
    help="Show the actions instead: what was done, and how often.",
)
@click.pass_context
def audit_summary_command(
    ctx: click.Context,
    since: str | None,
    until: str | None,
    limit: int,
    by_day: bool,
    by_action: bool,
) -> int:
    """The trail folded into counts by actor, by entity and by day."""
    if limit < 1:
        raise click.BadParameter("limit has to be at least 1", param_hint="--limit")
    app = app_of(ctx)
    with app.read() as repos:
        summary = audit_summary.build(
            repos,
            since=parse_bound(since, repos.session.timezone) if since else None,
            until=parse_bound(until, repos.session.timezone, upper=True) if until else None,
            limit=limit,
        )
    if by_day and by_action:
        raise click.BadParameter("pick one view: --by-day or --by-action", param_hint="--by-day")
    payload = summary.to_dict()
    if by_day:
        payload["rows"] = payload.pop("days")
    elif by_action:
        payload["rows"] = payload.pop("actions")
    return emit_payload(ctx, payload, title="audit summary")


@audit_group.command("verify")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.pass_context
def audit_verify_command(ctx: click.Context, path: Path) -> int:
    """Check that an exported audit file has not been edited since it was written."""
    result = verify_audit_export(path)
    status = emit_payload(ctx, {"rows": [result.to_dict()], "intact": result.intact}, title="audit verify")
    return status if result.intact else int(ExitCode.PARTIAL)
