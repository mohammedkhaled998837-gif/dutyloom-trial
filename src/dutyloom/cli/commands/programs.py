"""``dutyloom program`` commands: preference programs."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.programs import ProgramService
from dutyloom.domain.validation import require_code, require_name, require_period
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.rates import Rate
from dutyloom.spec.programs import PreferenceProgramDraft
from dutyloom.store.programs_repo import ProgramFilter


@click.group(name="program")
def programs_group() -> None:
    """Manage origin-based preference programs."""


@programs_group.command("add")
@click.option("--code", required=True)
@click.option("--name", required=True)
@click.option("--agreement", required=True, help="The agreement the program implements.")
@click.option("--reduced-rate", required=True, help="Rate under the program, e.g. 0%.")
@click.option("--origins", required=True, help="Comma-separated eligible origin codes.")
@click.option("--valid-from", required=True, help="First day the program applies (YYYY-MM-DD).")
@click.option("--valid-to", required=True, help="Last day the program applies (YYYY-MM-DD).")
@click.option("--no-certificate", is_flag=True, help="The program does not need a certificate.")
@click.option("--dry-run", is_flag=True, help="Register the program and undo it, so the report is real.")
@click.pass_context
def program_add(
    ctx: click.Context,
    code: str,
    name: str,
    agreement: str,
    reduced_rate: str,
    origins: str,
    valid_from: str,
    valid_to: str,
    no_certificate: bool,
    dry_run: bool,
) -> int:
    """Register a preference program."""
    app = app_of(ctx)
    origin_codes = tuple(part.strip().upper() for part in origins.split(",") if part.strip())
    if not origin_codes:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "--origins needs at least one country code")
    draft = PreferenceProgramDraft(
        code=require_code(code),
        name=require_name(name),
        agreement=require_name(agreement, field="agreement"),
        reduced_rate=Rate.parse(reduced_rate),
        requires_certificate=not no_certificate,
        origin_countries=origin_codes,
        valid_from=require_period(valid_from, valid_to),
    )
    with app.write() as repos:
        program = plan_or_apply(repos, dry_run, lambda: repos.programs.create(draft))
    detail = program.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "program": program.code}, title="program")


@programs_group.command("show")
@click.argument("code")
@click.pass_context
def program_show(ctx: click.Context, code: str) -> int:
    """One program with its period, its quotas and whether it applies today."""
    app = app_of(ctx)
    with app.read() as repos:
        program = repos.programs.require_by_code(require_code(code, field="program code"))
        file = ProgramService(repos).file_for(program.id)
    detail = file.to_dict()
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="program")


@programs_group.command("extend")
@click.argument("code")
@click.option("--to", "valid_to", required=True, help="The new last day of the agreement.")
@click.option("--dry-run", is_flag=True, help="Extend the program and undo it, so the report is real.")
@click.pass_context
def program_extend(ctx: click.Context, code: str, valid_to: str, dry_run: bool) -> int:
    """Move a program's last day forward when the agreement is renewed."""
    app = app_of(ctx)
    with app.write() as repos:
        program = repos.programs.require_by_code(require_code(code, field="program code"))
        service = ProgramService(repos)
        file = plan_or_apply(repos, dry_run, lambda: service.extend(program.id, valid_to=valid_to))
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "program": file.program.code, "rows": [detail]}, title="program")


@programs_group.command("list")
@click.option("--all", "include_inactive", is_flag=True, help="Include inactive programs.")
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def program_list(ctx: click.Context, include_inactive: bool, limit: int) -> int:
    """List preference programs."""
    app = app_of(ctx)
    with app.read() as repos:
        rows = repos.programs.all(ProgramFilter(active_only=not include_inactive, limit=limit))
    return emit_payload(
        ctx, {"rows": [program.to_dict() for program in rows], "count": len(rows)}, title="programs"
    )


@programs_group.command("activate")
@click.argument("code")
@click.option("--dry-run", is_flag=True, help="Activate the program and undo it, so the report is real.")
@click.pass_context
def program_activate(ctx: click.Context, code: str, dry_run: bool) -> int:
    """Make a program eligible again."""
    app = app_of(ctx)
    with app.write() as repos:
        program = repos.programs.require_by_code(require_code(code))
        active = plan_or_apply(repos, dry_run, lambda: repos.programs.set_active(program.id, True))
    detail = active.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "program": active.code}, title="program")


@programs_group.command("deactivate")
@click.argument("code")
@click.option("--dry-run", is_flag=True, help="Deactivate it and undo it, so the report is real.")
@click.pass_context
def program_deactivate(ctx: click.Context, code: str, dry_run: bool) -> int:
    """Stop a program from granting preference on new assessments."""
    app = app_of(ctx)
    with app.write() as repos:
        program = repos.programs.require_by_code(require_code(code))
        inactive = plan_or_apply(repos, dry_run, lambda: repos.programs.set_active(program.id, False))
    detail = inactive.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "program": inactive.code}, title="program")
