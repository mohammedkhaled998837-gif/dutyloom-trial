"""Declaration lifecycle: lodge, assess, amend, hold, clear, release, void.

Split out of the declarations module once that file passed 250 lines: a command
family gets its own file, and the group registers it here.
"""

from __future__ import annotations

from typing import Any

import click

from dutyloom.cli.common import app_of, emit_payload, fmt_of, plan_or_apply, require_declaration
from dutyloom.cli.render import notice_line
from dutyloom.clock import parse_instant
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.lodgement_preview import LodgementPreview


def _show_notices(ctx: click.Context, payload: dict[str, Any], notices: list[str]) -> None:
    """Keep JSON structured. Tables and CSV would otherwise hide list-valued notices."""
    if not notices or fmt_of(ctx) == "json":
        return
    text = notice_line(notices)
    if fmt_of(ctx) == "csv":
        payload["rows"] = [{**row, "notice": text} for row in payload.get("rows") or [{}]]
    else:
        payload["notice"] = text


@click.command("lodge")
@click.option("--declaration", "number", required=True)
@click.option(
    "--lodged-at",
    "lodged_at_text",
    default=None,
    help="When the declaration went in; the desk's clock by default.",
)
@click.option("--dry-run", is_flag=True, help="Show the checks, the charge and the quota, and write nothing.")
@click.pass_context
def declaration_lodge(ctx: click.Context, number: str, lodged_at_text: str | None, dry_run: bool) -> int:
    """Lodge a declaration: compute its assessment and consume any quota it uses."""
    app = app_of(ctx)
    lodged_at = parse_instant(lodged_at_text) if lodged_at_text else None
    if dry_run:
        # The preview runs where the lodge would run: inside a write session, in a savepoint. A
        # preview that only reads cannot promise what the write will do, which is how it once said
        # "would not lodge" while the lodge went ahead.
        with app.write() as repos:
            declaration = require_declaration(repos, number)
            if lodged_at is not None:
                repos.session.require_occurred(lodged_at)
            preview = plan_or_apply(
                repos, True, lambda: LodgementPreview(repos).preview(declaration.id, at=lodged_at)
            )
        payload = preview.to_dict()
        _show_notices(ctx, payload, preview.charge.get("notices", []))
        return emit_payload(ctx, payload, title="lodgement preview")
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        result = DeclarationService(repos).lodge(declaration.id, at=lodged_at)
    payload = result.to_dict()
    payload["rows"] = [line.to_dict() for line in result.build.lines]
    _show_notices(ctx, payload, result.build.notices)
    return emit_payload(ctx, payload, title="assessment")


@click.command("assess")
@click.option("--declaration", "number", required=True)
@click.option("--dry-run", is_flag=True, help="Assess it and undo it, so the report is real.")
@click.pass_context
def declaration_assess(ctx: click.Context, number: str, dry_run: bool) -> int:
    """Accept the assessment, moving the declaration to assessed."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        assessed = plan_or_apply(repos, dry_run, lambda: service.assess(declaration.id))
    detail = assessed.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": assessed.number}, title="declaration")


@click.command("amend")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="Why the declaration is being amended.")
@click.option("--dry-run", is_flag=True, help="Assess it and undo it, so the report is real.")
@click.pass_context
def declaration_amend(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Open an amendment; the next lodge creates a new assessment version."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        amended = plan_or_apply(repos, dry_run, lambda: service.amend(declaration.id, reason=reason))
    detail = amended.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": amended.number}, title="declaration")


@click.command("hold")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="Why the goods are being inspected.")
@click.option("--dry-run", is_flag=True, help="Run the hold and undo it, so the report is real.")
@click.pass_context
def declaration_hold(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Stop a declaration for inspection, keeping what it was."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        held = plan_or_apply(repos, dry_run, lambda: service.hold(declaration.id, reason=reason))
    detail = held.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": held.number}, title="declaration")


@click.command("clear")
@click.option("--declaration", "number", required=True)
@click.option("--dry-run", is_flag=True, help="Clear the hold and undo it, so the report is real.")
@click.pass_context
def declaration_clear(ctx: click.Context, number: str, dry_run: bool) -> int:
    """Clear an inspection hold and put the declaration back where it was."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        cleared = plan_or_apply(repos, dry_run, lambda: service.clear_hold(declaration.id))
    detail = cleared.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": cleared.number}, title="declaration")


@click.command("release")
@click.option("--declaration", "number", required=True)
@click.option("--dry-run", is_flag=True, help="Release the goods and undo it, so the report is real.")
@click.pass_context
def declaration_release(ctx: click.Context, number: str, dry_run: bool) -> int:
    """Release the goods once the duty is paid."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        released = plan_or_apply(repos, dry_run, lambda: service.release(declaration.id))
    detail = released.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": released.number}, title="declaration")


@click.command("void")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True)
@click.option("--dry-run", is_flag=True, help="Void the declaration and undo it, so the report is real.")
@click.pass_context
def declaration_void(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Void a declaration that should not have been raised."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        voided = plan_or_apply(repos, dry_run, lambda: service.void(declaration.id, reason=reason))
    detail = voided.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": voided.number}, title="declaration")


@click.command("discard")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="Why the draft is being removed.")
@click.option("--dry-run", is_flag=True, help="Assess it and undo it, so the report is real.")
@click.pass_context
def declaration_discard(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Remove a draft that was opened by mistake."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationService(repos)
        payload = plan_or_apply(repos, dry_run, lambda: service.discard(declaration.id, reason=reason))
    return emit_payload(ctx, {**payload, "rows": [payload]}, title="draft discarded")


def register_lifecycle(group: click.Group) -> None:
    """Attach the lifecycle commands to the declarations group."""
    for command in (
        declaration_lodge,
        declaration_assess,
        declaration_amend,
        declaration_hold,
        declaration_clear,
        declaration_release,
        declaration_void,
        declaration_discard,
    ):
        group.add_command(command)


__all__ = ["register_lifecycle"]
