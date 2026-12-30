"""``dutyloom data import-declarations``: a batch of drafts from a spreadsheet.

Its own module because the data module is at the size a reviewer can hold: this is one import
and belongs beside the others without crowding them.
"""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.io.declarations_import import import_declarations


def register_data_import_declarations(group: click.Group) -> None:
    """Add the declaration import to the data group."""

    @group.command("import-declarations")
    @click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
    @click.option("--dry-run", is_flag=True, help="Check the file and say what it would create.")
    @click.pass_context
    def data_import_declarations(ctx: click.Context, path: Path, dry_run: bool) -> int:
        """Create one draft declaration per row of a CSV file."""
        app = app_of(ctx)
        with app.write() as repos:
            result = import_declarations(repos, path, dry_run=dry_run)
        return emit_payload(ctx, result.to_dict(), title="declarations imported")


__all__ = ["register_data_import_declarations"]
