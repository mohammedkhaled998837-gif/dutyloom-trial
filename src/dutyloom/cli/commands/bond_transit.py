"""``dutyloom bond transit-*``: the journeys a bond backs.

Split out of :mod:`dutyloom.cli.commands.bonds` when that module reached the size a
reviewer can hold. A bonded movement is a journey with a deadline: it is opened, extended
when the authority grants it, closed when the goods arrive, and reported when it is not
closed in time.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration
from dutyloom.clock import parse_instant
from dutyloom.domain.bonds import BondService


def register_bond_transit(group: click.Group) -> None:
    """Add the bonded-movement commands to the bond group."""

    @group.command("transit-open")
    @click.option("--declaration", "number", required=True)
    @click.option("--bond", "bond_reference", required=True)
    @click.option("--destination", required=True, help="Destination office or country code.")
    @click.option("--days", type=int, required=True, help="Days until the movement must be closed.")
    @click.option("--dry-run", is_flag=True, help="Open the movement and undo it, so the report is real.")
    @click.pass_context
    def bond_transit_open(
        ctx: click.Context,
        number: str,
        bond_reference: str,
        destination: str,
        days: int,
        dry_run: bool,
    ) -> int:
        """Open a bonded movement with a deadline."""
        app = app_of(ctx)
        with app.write() as repos:
            bond = repos.billing.require_by_reference(bond_reference)
            declaration = require_declaration(repos, number)
            service = BondService(repos)
            movement = plan_or_apply(
                repos,
                dry_run,
                lambda: service.open_transit(
                    declaration_id=declaration.id, bond_id=bond.id, destination=destination, days=days
                ),
            )
        detail = movement.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(ctx, {"rows": [detail], "transit": movement.id}, title="bonded movement")

    @group.command("transit-close")
    @click.option("--transit", "transit_id", required=True)
    @click.option("--arrived-at", help="Actual arrival instant with offset, required after the deadline.")
    @click.option("--dry-run", is_flag=True, help="Close the movement and undo it, so the report is real.")
    @click.pass_context
    def bond_transit_close(ctx: click.Context, transit_id: str, dry_run: bool, arrived_at: str | None) -> int:
        """Close a bonded movement that arrived."""
        app = app_of(ctx)
        with app.write() as repos:
            service = BondService(repos)
            movement = plan_or_apply(
                repos,
                dry_run,
                lambda: service.close_transit(
                    transit_id, arrived_at=parse_instant(arrived_at) if arrived_at else None
                ),
            )
        detail = movement.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(ctx, {"rows": [detail], "transit": movement.id}, title="bonded movement")

    @group.command("transit-extend")
    @click.option("--transit", "transit_id", required=True)
    @click.option("--days", type=int, required=True, help="Days to push the deadline out.")
    @click.option("--reason", required=True, help="Why the extension was granted.")
    @click.option("--dry-run", is_flag=True, help="Extend the movement and undo it, so the report is real.")
    @click.pass_context
    def bond_transit_extend(
        ctx: click.Context, transit_id: str, days: int, reason: str, dry_run: bool
    ) -> int:
        """Push a bonded movement's deadline out when the authority grants an extension."""
        app = app_of(ctx)
        with app.write() as repos:
            service = BondService(repos)
            movement = plan_or_apply(
                repos, dry_run, lambda: service.extend_transit(transit_id, days=days, reason=reason)
            )
        detail = movement.to_dict()
        detail["dry_run"] = dry_run
        return emit_payload(ctx, {**detail, "transit": movement.id, "rows": [detail]}, title="movement")

    @group.command("transit-list")
    @click.pass_context
    def bond_transit_list(ctx: click.Context) -> int:
        """List open bonded movements, earliest deadline first."""
        app = app_of(ctx)
        with app.read() as repos:
            movements = repos.billing.open_transits()
            now = repos.session.clock.now()
        return emit_payload(
            ctx,
            {
                "rows": [
                    {**movement.to_dict(), "overdue": movement.is_overdue(now)} for movement in movements
                ],
                "count": len(movements),
            },
            title="bonded movements",
        )

    @group.command("transit-overdue")
    @click.pass_context
    def bond_transit_overdue(ctx: click.Context) -> int:
        """List bonded movements past their deadline, latest first."""
        app = app_of(ctx)
        with app.read() as repos:
            movements = BondService(repos).overdue_transits()
        rows = [{**movement.to_dict(), "overdue": True} for movement in movements]
        return emit_payload(
            ctx,
            {"rows": rows, "count": len(rows), "overdue": len(rows)},
            title="overdue movements",
        )
