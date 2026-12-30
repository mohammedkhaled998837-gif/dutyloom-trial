"""``dutyloom data export-documents`` and ``data export-disputes``: the audit pack.

Its own module because the data module is at the size a reviewer can hold: these are two
exports of the records an audit asks for and belong beside the others without crowding them.
"""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload, require_limit
from dutyloom.clock import parse_bound
from dutyloom.io.export import (
    export_certificates,
    export_disputes,
    export_documents,
    export_inspections,
)


def register_data_exports(group: click.Group) -> None:
    """Add the document and dispute exports to the data group."""

    @group.command("export-documents")
    @click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
    @click.option("--limit", type=int, default=5000, show_default=True)
    @click.option("--force", is_flag=True, help="Replace the file if it is already there.")
    @click.pass_context
    def data_export_documents(ctx: click.Context, path: Path, limit: int, force: bool) -> int:
        """Export the documents filed against declarations, with the paper trail."""
        app = app_of(ctx)
        with app.write() as repos:
            result = export_documents(repos, path, limit=limit, force=force)
        return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")

    @group.command("export-disputes")
    @click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
    @click.option("--limit", type=int, default=5000, show_default=True)
    @click.option("--force", is_flag=True, help="Replace the file if it is already there.")
    @click.pass_context
    def data_export_disputes(ctx: click.Context, path: Path, limit: int, force: bool) -> int:
        """Export disputes with the notes behind them and how each was resolved."""
        app = app_of(ctx)
        with app.write() as repos:
            result = export_disputes(repos, path, limit=limit, force=force)
        return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")

    @group.command("export-certificates")
    @click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
    @click.option("--since", "since_text", default=None, help="Lodged on or after this instant.")
    @click.option("--limit", type=int, default=5000, show_default=True)
    @click.option("--force", is_flag=True, help="Replace the file if it is already there.")
    @click.pass_context
    def data_export_certificates(
        ctx: click.Context, path: Path, since_text: str | None, limit: int, force: bool
    ) -> int:
        """Export the preference certificates claimed on, one row per certificate."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            result = export_certificates(
                repos,
                path,
                since=parse_bound(since_text, repos.session.timezone) if since_text else None,
                limit=limit,
                force=force,
            )
        return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")

    @group.command("export-inspections")
    @click.argument("path", type=click.Path(dir_okay=False, path_type=Path))
    @click.option("--since", "since_text", default=None, help="Held on or after this instant.")
    @click.option("--limit", type=int, default=5000, show_default=True)
    @click.option("--force", is_flag=True, help="Replace the file if it is already there.")
    @click.pass_context
    def data_export_inspections(
        ctx: click.Context, path: Path, since_text: str | None, limit: int, force: bool
    ) -> int:
        """Export every hold for inspection, one row per episode."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            result = export_inspections(
                repos,
                path,
                since=parse_bound(since_text, repos.session.timezone) if since_text else None,
                limit=limit,
                force=force,
            )
        return emit_payload(ctx, {"rows": [result.to_dict()], "path": str(result.path)}, title="export")


__all__ = ["register_data_exports"]
