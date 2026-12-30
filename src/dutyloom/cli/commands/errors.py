"""``dutyloom errors``: the crash ledger, read back."""

from __future__ import annotations

import click

from dutyloom.cli.common import emit_payload
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.telemetry import ledger_path, read, tally


@click.group(name="errors")
def errors_group() -> None:
    """Unexpected failures this installation has recorded."""


@errors_group.command("list")
@click.option("--limit", type=int, default=20, show_default=True)
@click.option("--counts", is_flag=True, help="Group by fingerprint instead of listing.")
@click.pass_context
def errors_list(ctx: click.Context, limit: int, counts: bool) -> None:
    """Recent crashes, newest first."""
    if limit < 1:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "limit has to be at least 1")
    if counts:
        every = [{"fingerprint": key, "count": value} for key, value in tally().items()]
        rows = every[:limit]
        emit_payload(
            ctx,
            {
                "ledger": str(ledger_path()),
                "count": len(rows),
                "rows_total": len(every),
                "rows_shown": len(rows),
                "rows": rows,
            },
            title=f"crash counts (showing {len(rows)} of {len(every)})",
        )
        return
    every_crash = read()
    rows = [
        {
            "fingerprint": crash.fingerprint,
            "kind": crash.kind,
            "message": crash.message,
            "where": crash.where,
            "occurred_at": crash.occurred_at.isoformat(),
        }
        for crash in every_crash[:limit]
    ]
    emit_payload(
        ctx,
        {
            "ledger": str(ledger_path()),
            "count": len(rows),
            "rows_total": len(every_crash),
            "rows_shown": len(rows),
            "rows": rows,
        },
        title=f"recorded crashes (showing {len(rows)} of {len(every_crash)})",
    )


@errors_group.command("show")
@click.argument("fingerprint")
@click.pass_context
def errors_show(ctx: click.Context, fingerprint: str) -> None:
    """One crash in full, with the traceback that produced it."""
    # Every crash in the ledger, not a page of it: a fingerprint that only appears in the older
    # half of the ledger is not "no crash recorded".
    matches = [crash for crash in read() if crash.fingerprint == fingerprint]
    if not matches:
        raise DutyloomError(
            ErrorCode.NOT_FOUND,
            f"no crash recorded under {fingerprint}",
            details={"ledger": str(ledger_path())},
        )
    latest = matches[0]
    emit_payload(
        ctx,
        {
            "fingerprint": latest.fingerprint,
            "kind": latest.kind,
            "message": latest.message,
            "where": latest.where,
            "occurred_at": latest.occurred_at.isoformat(),
            "argv": list(latest.argv),
            "occurrences": len(matches),
            "traceback": latest.traceback_text,
        },
        title="crash detail",
    )


__all__ = ["errors_group"]
