"""``dutyloom bond deferrals``: the draws a bond is still holding."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload
from dutyloom.domain.bonds import BondService


def register_bond_deferrals(group: click.Group) -> None:
    """Add the deferrals command to the bond group."""

    @group.command("deferrals")
    @click.argument("reference")
    @click.option("--limit", type=int, default=100, show_default=True)
    @click.pass_context
    def bond_deferrals(ctx: click.Context, reference: str, limit: int) -> int:
        """List the draws a bond is still holding, oldest first."""
        app = app_of(ctx)
        with app.read() as repos:
            bond = repos.billing.require_by_reference(reference)
            payload = BondService(repos).deferrals(bond.id, limit=limit)
        return emit_payload(ctx, {**payload, "bond": bond.reference}, title="bond deferrals")
