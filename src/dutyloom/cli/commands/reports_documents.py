"""``dutyloom report document-gaps``: the papers still missing before lodgement.

Its own module because the reports modules are at the size a reviewer can hold: this is one
report and belongs beside the others without crowding them.
"""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import WINDOW_END_HELP, app_of, emit_payload, require_limit
from dutyloom.clock import parse_bound
from dutyloom.errors import ExitCode
from dutyloom.reports import (
    document_gaps,
    document_timing,
    documents,
    heading_documents,
    lodgement_queue,
    manifest_check,
    unapplied,
)


def register_report_documents(group: click.Group) -> None:
    """Add the document-gaps report to the reports group."""

    @group.command("unapplied")
    @click.option("--limit", type=int, default=5000, show_default=True, help="How many payments to read.")
    @click.pass_context
    def report_unapplied(ctx: click.Context, limit: int) -> int:
        """Money the broker is holding that no charge has claimed, oldest first."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = unapplied.build(repos, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="unapplied money")

    @group.command("manifest-check")
    @click.option("--shipment", "reference", required=True, help="The shipment to compare against.")
    @click.option(
        "--file",
        "path",
        required=True,
        type=click.Path(exists=True, dir_okay=False, path_type=Path),
        help="Packing list CSV with heading and quantity columns.",
    )
    @click.pass_context
    def report_manifest_check(ctx: click.Context, reference: str, path: Path) -> int:
        """Compare a shipment's declared lines with a packing list."""
        app = app_of(ctx)
        with app.read() as repos:
            report = manifest_check.build(repos, reference, path)
        status = emit_payload(ctx, report.to_dict(), title="manifest check")
        return status if report.clean else int(ExitCode.PARTIAL)

    @group.command("heading-documents")
    @click.option(
        "--limit", type=int, default=500, show_default=True, help="How many declarations to read per state."
    )
    @click.pass_context
    def report_heading_documents(ctx: click.Context, limit: int) -> int:
        """Which headings ask for a paper of their own, and who is still short of it."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = heading_documents.build(repos, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="heading documents")

    @group.command("document-timing")
    @click.option("--limit", type=int, default=5000, show_default=True, help="How many declarations to read.")
    @click.pass_context
    def report_document_timing(ctx: click.Context, limit: int) -> int:
        """Lodged declarations whose papers came after the entry, or never came."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = document_timing.build(repos, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="document timing")

    @group.command("document-gaps")
    @click.option(
        "--limit", type=int, default=200, show_default=True, help="How many declarations to read per state."
    )
    @click.pass_context
    def report_document_gaps(ctx: click.Context, limit: int) -> int:
        """Which open declarations are still missing a document the desk asks for."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            report = document_gaps.build(repos, limit=limit)
        return emit_payload(ctx, report.to_dict(), title="document gaps")

    @group.command("documents")
    @click.option("--since", "since_text", required=True, help="ISO-8601 instant the register starts at.")
    @click.option("--until", "until_text", required=True, help=WINDOW_END_HELP)
    @click.pass_context
    def report_documents(ctx: click.Context, since_text: str, until_text: str) -> int:
        """The documents filed in a period, with the declaration behind each one."""
        app = app_of(ctx)
        with app.read() as repos:
            register = documents.build(
                repos,
                start=parse_bound(since_text, repos.session.timezone),
                end=parse_bound(until_text, repos.session.timezone, upper=True),
            )
        return emit_payload(ctx, register.to_dict(), title="documents filed")

    @group.command("lodgement-queue")
    @click.option(
        "--limit", type=int, default=200, show_default=True, help="How many declarations to read per state."
    )
    @click.pass_context
    def report_lodgement_queue(ctx: click.Context, limit: int) -> int:
        """Which open declarations can be lodged now, and what is holding the rest."""
        limit = require_limit(limit)
        app = app_of(ctx)
        with app.read() as repos:
            queue = lodgement_queue.build(repos, limit=limit)
        return emit_payload(ctx, queue.to_dict(), title="lodgement queue")


__all__ = ["register_report_documents"]
