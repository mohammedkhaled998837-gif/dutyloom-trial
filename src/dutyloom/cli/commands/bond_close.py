"""``dutyloom bond close`` and ``bond closable``: retiring a facility.

Its own module because the bonds module is at the size a reviewer can hold: these are two
commands about one subject and belong beside the others without crowding them.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.bonds import BondService
from dutyloom.errors import ExitCode


def register_bond_close(group: click.Group) -> None:
    """Add the close and closable commands to the bonds group."""

    @group.command("close")
    @click.argument("reference")
    @click.option("--reason", required=True, help="Why the facility is being closed.")
    @click.option(
        "--dry-run",
        is_flag=True,
        help="Run the close and undo it, so the report describes the real effect.",
    )
    @click.pass_context
    def bond_close(ctx: click.Context, reference: str, reason: str, dry_run: bool) -> int:
        """Close a facility once nothing is deferred under it."""
        app = app_of(ctx)
        with app.write() as repos:
            bond = repos.billing.require_by_reference(reference)
            service = BondService(repos)
            closed = plan_or_apply(repos, dry_run, lambda: service.close(bond.id, reason=reason))
        detail = closed.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {**detail, "bond": closed.reference, "rows": [detail]},
            title="bond closed",
        )

    @group.command("closable")
    @click.argument("reference")
    @click.pass_context
    def bond_closable(ctx: click.Context, reference: str) -> int:
        """Whether a bond can be closed now, and what is stopping it."""
        app = app_of(ctx)
        with app.read() as repos:
            bond = repos.billing.require_by_reference(reference)
            answer = BondService(repos).closable(bond.id)
        status = emit_payload(ctx, {**answer, "rows": [answer]}, title="bond closable")
        return status if answer["closable"] else int(ExitCode.PARTIAL)


__all__ = ["register_bond_close"]
