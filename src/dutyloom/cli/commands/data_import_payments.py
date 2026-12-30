"""``dutyloom data import-payments``: a day's receipts from a bank export.

Its own module because the data module is at the size a reviewer can hold: this is one import
and belongs beside the others without crowding them.
"""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.io.payments_import import import_payments


def register_data_import_payments(group: click.Group) -> None:
    """Add the payment import to the data group."""

    @group.command("import-payments")
    @click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.option("--dry-run", is_flag=True, help="Check the file and say what it would record.")
    @click.option(
        "--no-allocate",
        is_flag=True,
        help="Record the money without settling anything; allocate it later.",
    )
    @click.pass_context
    def data_import_payments(ctx: click.Context, path: Path, dry_run: bool, no_allocate: bool) -> int:
        """Record one payment per row of a bank export CSV."""
        app = app_of(ctx)
        with app.write() as repos:
            result = import_payments(repos, path, dry_run=dry_run, auto_allocate=not no_allocate)
        return emit_payload(ctx, result.to_dict(), title="payments imported")


__all__ = ["register_data_import_payments"]
