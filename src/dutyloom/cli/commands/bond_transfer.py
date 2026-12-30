"""``dutyloom bond transfer``: moving deferred duty between two facilities."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.domain.bonds import BondService
from dutyloom.money import Money


def register_bond_transfer(group: click.Group) -> None:
    """Add the transfer command to the bond group."""

    @group.command("transfer")
    @click.option("--from", "from_reference", required=True, help="The bond the duty is on now.")
    @click.option("--to", "to_reference", required=True, help="The bond it moves to.")
    @click.option("--declaration", "number", required=True)
    @click.option("--amount", required=True, help="How much deferred duty moves.")
    @click.option("--dry-run", is_flag=True, help="Move the duty and undo it, so the report is real.")
    @click.pass_context
    def bond_transfer(
        ctx: click.Context,
        from_reference: str,
        to_reference: str,
        number: str,
        amount: str,
        dry_run: bool,
    ) -> int:
        """Move deferred duty from one bond onto another of the same trader."""
        app = app_of(ctx)
        with app.write() as repos:
            source = repos.billing.require_by_reference(from_reference.strip())
            target = repos.billing.require_by_reference(to_reference.strip())
            declaration = require_declaration(repos, number)
            service = BondService(repos)
            result = plan_or_apply(
                repos,
                dry_run,
                lambda: service.transfer(
                    source.id, target.id, declaration_id=declaration.id, amount=Money.parse(amount)
                ),
            )
        detail = result.bond.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {
                **detail,
                "bond": result.bond.reference,
                "moved": result.deferred.format(symbol="$"),
                "declaration": declaration.number,
                "rows": [detail],
            },
            title="deferral moved",
        )
