"""``dutyloom data`` commands: imports, exports, backups and integrity."""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.clock import UTC, Clock
from dutyloom.config import Settings
from dutyloom.domain.scheduling import SweepService
from dutyloom.errors import DutyloomError, ErrorCode, ExitCode
from dutyloom.io.backup import create_backup, restore_backup, verify_backup
from dutyloom.io.export import export_declarations, export_lines, export_payments
from dutyloom.io.lines_import import import_lines
from dutyloom.io.tariff_import import import_schedule


@click.group(name="data")
def data_group() -> None:
    """Move data in and out, and keep backups."""


@data_group.command("import-tariff")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--dry-run", is_flag=True, help="Validate the file and report what would change.")
@click.pass_context
def data_import_tariff(ctx: click.Context, path: Path, dry_run: bool) -> int:
    """Import a tariff schedule from CSV, all or nothing."""
    app = app_of(ctx)
    with app.write() as repos:
        outcome = import_schedule(repos, path, dry_run=dry_run)
    payload = outcome.to_dict()
    payload["rows"] = [
        {"code": heading.code, "basis": heading.basis.value} for heading in outcome.created
    ] or [{"code": draft.code, "basis": draft.basis.value} for draft in outcome.planned]
    emit_payload(ctx, payload, title="imported headings")
    return int(ExitCode.PARTIAL if outcome.skipped else ExitCode.OK)


@data_group.command("import-lines")
@click.option("--declaration", "number", required=True)
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--dry-run",
    is_flag=True,
    help="Run the import and undo it, so the report describes the real effect.",
)
@click.pass_context
def data_import_lines(ctx: click.Context, number: str, path: Path, dry_run: bool) -> int:
    """Import declaration lines from CSV into a draft declaration."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        outcome = plan_or_apply(repos, dry_run, lambda: import_lines(repos, declaration.id, path))
    payload = outcome.to_dict()
    return emit_payload(ctx, payload, title="imported lines")


@data_group.command("export-declarations")
@click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--limit", type=int, default=1000, show_default=True)
@click.option("--force", is_flag=True, help="Replace the file if it is already there.")
@click.pass_context
def data_export_declarations(ctx: click.Context, path: Path, limit: int, force: bool) -> int:
    """Export declarations with their current assessment totals."""
    app = app_of(ctx)
    with app.write() as repos:
        result = export_declarations(repos, path, limit=limit, force=force)
    return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")


@data_group.command("export-lines")
@click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--limit", type=int, default=5000, show_default=True)
@click.option("--force", is_flag=True, help="Replace the file if it is already there.")
@click.pass_context
def data_export_lines(ctx: click.Context, path: Path, limit: int, force: bool) -> int:
    """Export assessed lines with the rule that produced each duty amount."""
    app = app_of(ctx)
    with app.write() as repos:
        result = export_lines(repos, path, limit=limit, force=force)
    return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")


@data_group.command("export-payments")
@click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--limit", type=int, default=1000, show_default=True)
@click.option("--force", is_flag=True, help="Replace the file if it is already there.")
@click.pass_context
def data_export_payments(ctx: click.Context, path: Path, limit: int, force: bool) -> int:
    """Export payments with how much of each has been allocated."""
    app = app_of(ctx)
    with app.write() as repos:
        result = export_payments(repos, path, limit=limit, force=force)
    return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")


@data_group.command("backup")
@click.argument("path", type=click.Path(dir_okay=False, path_type=Path), required=False)
@click.option("--force", is_flag=True, help="Replace the file if it is already there.")
@click.pass_context
def data_backup(ctx: click.Context, path: Path | None, force: bool) -> int:
    """Write a consistent, checksummed backup.

    Without a path the backup goes to the configured backup directory, which is
    the one the nightly job in the runbook uses.
    """
    app = app_of(ctx)
    target = path or _default_backup_path(app.settings, app.clock)
    store = app.prepare()
    try:
        info = create_backup(store, target, force=force)
    finally:
        store.close()
    return emit_payload(ctx, {"rows": [info.to_dict()], "path": str(info.path)}, title="backup")


def _default_backup_path(settings: Settings, clock: Clock) -> Path:
    """The configured backup directory, with the clock's stamp on the name inside it.

    The stamp comes from the injected clock, so a backup written under a pinned clock has a name a
    test can predict, and two backups in the same run cannot quietly claim the same name.
    """
    if settings.backup_dir is None:
        raise DutyloomError(
            ErrorCode.CONFIG_INVALID,
            "no backup path was given and no backup directory is configured",
            details={"env": "DUTYLOOM_BACKUP_DIR"},
        )
    stamp = clock.now().astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return settings.backup_dir / f"dutyloom-{stamp}.db"


@data_group.command("verify")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.pass_context
def data_verify(ctx: click.Context, path: Path) -> int:
    """Verify a backup's checksum and integrity."""
    info = verify_backup(path)
    return emit_payload(ctx, {"rows": [info.to_dict()], "path": str(info.path)}, title="backup")


@data_group.command("restore")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--yes", is_flag=True, help="Confirm replacing the live database.")
@click.pass_context
def data_restore(ctx: click.Context, path: Path, yes: bool) -> int:
    """Replace the live database with a verified backup."""
    if not yes:
        click.echo("refusing to replace the database without --yes", err=True)
        return int(ExitCode.INVALID)
    app = app_of(ctx)
    store = app.prepare()
    try:
        info = restore_backup(store, path)
    finally:
        store.close()
    return emit_payload(ctx, {"rows": [info.to_dict()], "path": str(info.path)}, title="restore")


@data_group.command("sweep")
@click.option("--dry-run", is_flag=True, help="Report what would change without changing it.")
@click.pass_context
def data_sweep(ctx: click.Context, dry_run: bool) -> int:
    """Expire stale bonds and movements, and close finished quota periods."""
    app = app_of(ctx)
    with app.write() as repos:
        report = SweepService(repos).run(dry_run=dry_run)
    payload = report.to_dict()
    emit_payload(ctx, payload, title="sweep")
    return int(ExitCode.OK)


from dutyloom.cli.commands.data_day import register_data_day  # noqa: E402

register_data_day(data_group)

from dutyloom.cli.commands.data_exports import register_data_exports  # noqa: E402

register_data_exports(data_group)


from dutyloom.cli.commands.data_health import register_data_health  # noqa: E402

register_data_health(data_group)


from dutyloom.cli.commands.data_import_declarations import (  # noqa: E402
    register_data_import_declarations,
)

register_data_import_declarations(data_group)


from dutyloom.cli.commands.data_import_documents import (  # noqa: E402
    register_data_import_documents,
)

register_data_import_documents(data_group)


from dutyloom.cli.commands.data_import_payments import register_data_import_payments  # noqa: E402

register_data_import_payments(data_group)
