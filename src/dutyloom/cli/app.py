"""The root command and the process entry point.

Failures are translated here and nowhere else: a :class:`DutyloomError` becomes a
JSON envelope on stderr (or a readable line in table mode) and the process exits
with the status the error carries. Exit statuses are the contract:

* ``0`` answered in full,
* ``1`` negative or partial answer,
* ``2`` unusable input or environment.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import click

from dutyloom.cli.commands import (  # noqa: F401 - registers their commands
    declaration_clone,
    declaration_compare,
    declaration_duplicates,
    declaration_history,
    declaration_line_edit,
    declaration_readiness,
    declaration_valuation,
    payment_history,
    reports_changes,
    reports_credit,
    reports_debt,
    reports_duty,
    reports_flow,
    reports_gate,
    reports_ledger,
    reports_licence,
    reports_ops,
    reports_quota,
)
from dutyloom.cli.commands.audit import audit_group
from dutyloom.cli.commands.bonds import bonds_group
from dutyloom.cli.commands.config import config_group
from dutyloom.cli.commands.data import data_group
from dutyloom.cli.commands.declaration_merge import register_declaration_merge
from dutyloom.cli.commands.declaration_waivers import register_declaration_waivers
from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.commands.disputes import disputes_group
from dutyloom.cli.commands.drawback import drawback_group
from dutyloom.cli.commands.errors import errors_group
from dutyloom.cli.commands.fx import fx_group
from dutyloom.cli.commands.licences import licences_group
from dutyloom.cli.commands.payments import payments_group
from dutyloom.cli.commands.programs import programs_group
from dutyloom.cli.commands.quotas import quotas_group
from dutyloom.cli.commands.reports import reports_group
from dutyloom.cli.commands.shipments import shipments_group
from dutyloom.cli.commands.tariff import tariff_group
from dutyloom.cli.commands.trader_status import register_trader_status
from dutyloom.cli.commands.traders import traders_group
from dutyloom.cli.context import AppContext, build_context
from dutyloom.cli.render import emit
from dutyloom.config import Settings
from dutyloom.errors import DutyloomError, ExitCode
from dutyloom.logging import Logger, configure_logging, silent_logger
from dutyloom.metrics import METRICS
from dutyloom.telemetry import capture, ledger_path
from dutyloom.version import __version__


@click.group(name="dutyloom", context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(version=__version__, prog_name="dutyloom")
@click.option(
    "--db",
    "db_path",
    type=click.Path(dir_okay=False, path_type=str),
    default=None,
    help="Path to the SQLite database (default: $DUTYLOOM_DB_PATH or ./dutyloom.db).",
)
@click.option("--actor", default=None, help="Name recorded in the audit trail for every write.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "kv", "json", "csv"]),
    default=None,
    help="Output shape for every command in this run.",
)
@click.option("--page-size", type=int, default=None, help="Default page size for listings.")
@click.pass_context
def cli(
    ctx: click.Context,
    db_path: str | None,
    actor: str | None,
    output_format: str | None,
    page_size: int | None,
) -> None:
    """Dutyloom: customs declarations, duty assessment and drawback."""
    try:
        settings = Settings.from_env(os.environ).with_overrides(
            db_path=None if db_path is None else Path(db_path),
            actor=actor,
            output_format=output_format,
            page_size=page_size,
        )
    except DutyloomError as exc:
        raise click.UsageError(f"{exc.code.value}: {exc.message}") from exc
    ctx.obj = build_context(settings)


for group in (
    traders_group,
    tariff_group,
    programs_group,
    quotas_group,
    fx_group,
    shipments_group,
    declarations_group,
    payments_group,
    bonds_group,
    disputes_group,
    drawback_group,
    licences_group,
    reports_group,
    data_group,
    audit_group,
    config_group,
    errors_group,
):
    cli.add_command(group)

register_declaration_merge(declarations_group)
register_declaration_waivers(declarations_group)
register_trader_status(traders_group)


def _report_error(error: DutyloomError, fmt: str) -> None:
    if fmt == "json":
        json.dump(error.to_dict(), sys.stderr, indent=2, sort_keys=True)
        sys.stderr.write("\n")
    else:
        sys.stderr.write(f"error [{error.code.value}]: {error.message}\n")
        if error.details:
            rendered = json.dumps(error.details, sort_keys=True, default=str)
            sys.stderr.write(f"  details: {rendered}\n")


def _runtime_logger() -> Logger:
    """The process logger, configured from the environment and never fatal.

    A bad log level is a configuration mistake the caller will hear about from
    the command itself; it must not be the reason the command cannot start, so a
    broken configuration falls back to a logger that discards its output.
    """
    level = os.environ.get("DUTYLOOM_LOG_LEVEL", "info").strip() or "info"
    as_json = os.environ.get("DUTYLOOM_LOG_JSON", "").strip().lower() in {"1", "true", "yes"}
    try:
        return configure_logging(level, json_output=as_json, actor=os.environ.get("DUTYLOOM_ACTOR"))
    except DutyloomError:
        return silent_logger()


def main(args: Sequence[str] | None = None) -> int:
    """Run the CLI, logging one start and one finish line per invocation.

    The request id ties those two lines together, which is what makes a shared
    database readable in a log: two brokers running at once interleave, and the
    id is the only thing that says which finish belongs to which start.
    """
    logger = _runtime_logger()
    request_id = secrets.token_hex(6)
    started = time.monotonic()
    logger.info(
        "command.started",
        request_id=request_id,
        argv=list(args) if args is not None else sys.argv[1:],
    )
    status = _run(args, logger=logger, request_id=request_id)
    logger.info(
        "command.finished",
        request_id=request_id,
        status=status,
        duration_ms=round((time.monotonic() - started) * 1000, 3),
    )
    return status


def _run(
    args: Sequence[str] | None = None,
    *,
    logger: Logger | None = None,
    request_id: str = "",
) -> int:
    """Run the CLI and return the process exit status."""
    log = logger or silent_logger()
    argv = list(args) if args is not None else None
    fmt = "table"
    try:
        result = cli.main(args=argv, prog_name="dutyloom", standalone_mode=False)
    except click.ClickException as exc:
        exc.show()
        return int(ExitCode.INVALID)
    except click.Abort:
        sys.stderr.write("aborted\n")
        return int(ExitCode.INVALID)
    except DutyloomError as exc:
        METRICS.record("command.failed", code=exc.code.value)
        log.error(
            "command.failed",
            request_id=request_id,
            code=exc.code.value,
            message=exc.message,
            details=exc.details,
        )
        _report_error(exc, fmt)
        return int(exc.exit_code)
    except BrokenPipeError:
        return int(ExitCode.OK)
    except Exception as exc:
        _report_crash(exc, argv or [], log)
        return int(ExitCode.INVALID)
    return int(result) if isinstance(result, int) else int(ExitCode.OK)


def _report_crash(exc: BaseException, argv: list[str], log: Logger) -> None:
    """Record an unexpected failure, then say where it was recorded.

    A traceback on stderr is gone when the terminal scrolls; the ledger keeps it,
    and the line printed here names the fingerprint so the next report can be
    matched against it.
    """
    result = capture(exc, argv=argv)
    log.error(
        "command.crashed",
        kind=result.crash.kind,
        fingerprint=result.crash.fingerprint,
        forwarded=result.forwarded,
    )
    sys.stderr.write(
        f"internal error [{result.crash.fingerprint}]: {result.crash.kind}: {result.crash.message}\n"
    )
    sys.stderr.write(
        f"  recorded in {ledger_path()}; run 'dutyloom errors show "
        f"{result.crash.fingerprint}' for the traceback\n"
    )


def error_envelope(error: DutyloomError) -> dict[str, object]:
    """The JSON shape a failing command would print, for tests and docs."""
    return error.to_dict()


def context_for(settings: Settings) -> AppContext:
    """Build a context without going through click, for library callers."""
    return build_context(settings)


__all__ = ["cli", "context_for", "emit", "error_envelope", "main"]
