"""``dutyloom declaration merge``: two drafts for one consignment become one.

Its own module because the declarations module is already the size a reviewer can hold, and this
is one command with its own rules rather than another line on that page.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.declaration_merge import DeclarationMerge
from dutyloom.domain.validation import require_code


def register_declaration_merge(group: click.Group) -> None:
    """Add the merge command to the declarations group."""

    @group.command("merge")
    @click.argument("reference")
    @click.option("--into", "into_reference", required=True, help="The declaration that survives.")
    @click.option("--reason", required=True, help="Why these were one declaration.")
    @click.option("--dry-run", is_flag=True, help="Merge them and undo it, so the report is real.")
    @click.pass_context
    def declaration_merge(
        ctx: click.Context, reference: str, into_reference: str, reason: str, dry_run: bool
    ) -> int:
        """Move every line from one draft onto another and discard the empty one."""
        app = app_of(ctx)
        with app.write() as repos:
            source = repos.declarations.require_by_number(require_code(reference, field="reference"))
            target = repos.declarations.require_by_number(require_code(into_reference, field="reference"))
            merger = DeclarationMerge(repos)
            result = plan_or_apply(
                repos,
                dry_run,
                lambda: merger.merge(source_id=source.id, target_id=target.id, reason=reason),
            )
        payload = result.to_dict()
        return emit_payload(ctx, payload, title="declarations merged")


__all__ = ["register_declaration_merge"]
