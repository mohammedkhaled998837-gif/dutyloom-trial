"""``dutyloom declaration readiness``: every reason a lodgement would be refused.

Its own module because the declarations modules are at the size a reviewer can hold:
this command is one screen and belongs beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.commands.declarations import declarations_group
from dutyloom.cli.common import app_of, emit_payload, require_declaration
from dutyloom.domain.declarations import DeclarationService
from dutyloom.errors import ExitCode


@declarations_group.command("readiness")
@click.option("--declaration", "number", required=True)
@click.pass_context
def declaration_readiness(ctx: click.Context, number: str) -> int:
    """Check every rule a lodgement would be refused by, without lodging."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = DeclarationService(repos).readiness(declaration.id)
    status = emit_payload(ctx, {**payload, "rows": payload["checks"]}, title="readiness")
    if payload["ready"]:
        return status
    return int(ExitCode.PARTIAL)


__all__ = ["declaration_readiness"]
