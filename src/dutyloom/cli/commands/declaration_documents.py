"""``dutyloom declaration attach``, ``documents`` and ``detach``: the papers behind a declaration.

Its own module because the declarations module is at the size a reviewer can hold: these are
three commands about one subject and belong beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.domain.declaration_documents import DeclarationDocumentService


@declarations_group.command("attach")
@click.option("--declaration", "number", required=True)
@click.option("--kind", required=True, help="What the paper is: invoice, bill-of-lading, certificate.")
@click.option("--reference", required=True, help="The reference on its face, as written.")
@click.option("--issued", "issued_on", default=None, help="The day it was issued, YYYY-MM-DD.")
@click.option("--notes", default=None)
@click.option("--dry-run", is_flag=True, help="File the paper and undo it, so the report is real.")
@click.pass_context
def declaration_attach(
    ctx: click.Context,
    number: str,
    kind: str,
    reference: str,
    issued_on: str | None,
    notes: str | None,
    dry_run: bool,
) -> int:
    """File a document against a declaration, by the reference on its face."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationDocumentService(repos)
        document = plan_or_apply(
            repos,
            dry_run,
            lambda: service.attach(
                declaration.id, kind=kind, reference=reference, issued_on=issued_on, notes=notes
            ),
        )
    detail = document.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(
        ctx,
        {**detail, "document": document.id, "declaration": declaration.number, "rows": [detail]},
        title="document filed",
    )


@declarations_group.command("documents")
@click.argument("number")
@click.pass_context
def declaration_documents(ctx: click.Context, number: str) -> int:
    """The documents filed against a declaration."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = DeclarationDocumentService(repos).documents(declaration.id)
    return emit_payload(ctx, payload, title="declaration documents")


@declarations_group.command("detach")
@click.option("--declaration", "number", required=True)
@click.option("--document", "document_id", required=True)
@click.option("--dry-run", is_flag=True, help="Take the paper off and undo it, so the report is real.")
@click.pass_context
def declaration_detach(ctx: click.Context, number: str, document_id: str, dry_run: bool) -> int:
    """Take a document off a draft declaration."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        service = DeclarationDocumentService(repos)
        document = plan_or_apply(repos, dry_run, lambda: service.detach(declaration.id, document_id))
    detail = document.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(
        ctx,
        {**detail, "document": document.id, "declaration": declaration.number, "rows": [detail]},
        title="document removed",
    )


@declarations_group.command("copy-documents")
@click.option("--declaration", "number", required=True, help="The declaration the papers are filed on.")
@click.option("--from", "source", required=True, help="The declaration the papers are copied from.")
@click.option("--dry-run", is_flag=True, help="Copy the papers and undo it, so the report is real.")
@click.pass_context
def declaration_copy_documents(ctx: click.Context, number: str, source: str, dry_run: bool) -> int:
    """File the same papers on this declaration as another one on the same shipment."""
    app = app_of(ctx)
    with app.write() as repos:
        target = require_declaration(repos, number)
        origin = require_declaration(repos, source)
        service = DeclarationDocumentService(repos)
        payload = plan_or_apply(repos, dry_run, lambda: service.copy_from(target.id, origin.id))
    return emit_payload(ctx, payload, title="documents copied")


__all__ = [
    "declaration_attach",
    "declaration_copy_documents",
    "declaration_detach",
    "declaration_documents",
]
