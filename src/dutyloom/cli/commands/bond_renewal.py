"""``dutyloom bond renew``: a surety renewed onto a new reference."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.clock import parse_instant
from dutyloom.domain.bonds import BondService
from dutyloom.domain.validation import require_reference
from dutyloom.money import Money


def register_bond_renewal(group: click.Group) -> None:
    """Add the renewal command to the bond group."""

    @group.command("renew")
    @click.option("--bond", "bond_reference", required=True, help="The bond being replaced.")
    @click.option("--reference", required=True, help="Reference for the renewed bond.")
    @click.option("--valid-until", required=True, help="The new expiry, as an ISO-8601 instant.")
    @click.option("--limit", default=None, help="The new limit; defaults to the old one.")
    @click.option("--dry-run", is_flag=True, help="Renew the bond and undo it, so the report is real.")
    @click.pass_context
    def bond_renew(
        ctx: click.Context,
        bond_reference: str,
        reference: str,
        valid_until: str,
        limit: str | None,
        dry_run: bool,
    ) -> int:
        """Continue a bond onto a new reference when the surety is renewed."""
        app = app_of(ctx)
        with app.write() as repos:
            previous = repos.billing.require_by_reference(bond_reference.strip())
            service = BondService(repos)
            renewed = plan_or_apply(
                repos,
                dry_run,
                lambda: service.renew(
                    previous.id,
                    reference=require_reference(reference),
                    valid_until=parse_instant(valid_until),
                    limit=Money.parse(limit) if limit else None,
                ),
            )
        detail = renewed.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(
            ctx,
            {**detail, "bond": renewed.id, "renews": previous.reference, "rows": [detail]},
            title="bond renewed",
        )
