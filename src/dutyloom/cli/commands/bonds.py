"""``dutyloom bond`` commands: deferred duty and bonded transit."""

from __future__ import annotations

import click

from dutyloom.cli.commands.bond_deferrals import register_bond_deferrals
from dutyloom.cli.commands.bond_renewal import register_bond_renewal
from dutyloom.cli.commands.bond_transfer import register_bond_transfer
from dutyloom.cli.commands.bond_transit import register_bond_transit
from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_declaration, require_trader
from dutyloom.clock import day_of, parse_instant
from dutyloom.domain.bonds import BondService
from dutyloom.domain.validation import require_code, require_reference
from dutyloom.money import Money
from dutyloom.spec.enums import BondKind


@click.group(name="bond")
def bonds_group() -> None:
    """Manage bonds and bonded movements."""


register_bond_renewal(bonds_group)
register_bond_transfer(bonds_group)
register_bond_deferrals(bonds_group)
register_bond_transit(bonds_group)


@bonds_group.command("add")
@click.option("--trader", "trader_code", required=True)
@click.option("--reference", required=True, help="Bond reference, unique.")
@click.option("--kind", type=click.Choice([kind.value for kind in BondKind]), required=True)
@click.option("--limit", required=True, help="Maximum duty the bond may defer.")
@click.option("--valid-until", required=True, help="ISO-8601 instant the bond stops being usable.")
@click.option("--dry-run", is_flag=True, help="Register the bond and undo it, so the report is real.")
@click.pass_context
def bond_add(
    ctx: click.Context,
    trader_code: str,
    reference: str,
    kind: str,
    limit: str,
    valid_until: str,
    dry_run: bool,
) -> int:
    """Register a bond."""
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(trader_code, field="trader code"))
        service = BondService(repos)
        bond = plan_or_apply(
            repos,
            dry_run,
            lambda: service.create(
                trader_id=trader.id,
                reference=require_reference(reference),
                kind=BondKind.parse(kind, field="bond kind"),
                limit=Money.parse(limit),
                valid_until=parse_instant(valid_until),
            ),
        )
    detail = bond.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "bond": bond.reference}, title="bond")


@bonds_group.command("list")
@click.option("--trader", "trader_code", default=None)
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def bond_list(ctx: click.Context, trader_code: str | None, limit: int) -> int:
    """List bonds with their remaining room."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
        bonds = repos.billing.bonds(trader_id, limit=limit)
        now = repos.session.clock.now()
        tz = repos.session.timezone
        today = day_of(now, tz)
        rows = [
            {
                **bond.to_dict(),
                "state": "expired" if bond.expired_at(now) else bond.state.value,
                "available": bond.available().format(symbol="$"),
                "days_left": (day_of(bond.valid_until, tz) - today).days,
                "usable": bond.is_usable_at(now),
            }
            for bond in bonds
        ]
    return emit_payload(ctx, {"rows": rows, "count": len(rows)}, title="bonds")


@bonds_group.command("show")
@click.argument("reference")
@click.pass_context
def bond_show(ctx: click.Context, reference: str) -> int:
    """One facility, with what it covers, what is left and how long it has."""
    app = app_of(ctx)
    with app.read() as repos:
        bond = repos.billing.require_by_reference(reference)
        now = repos.session.clock.now()
        tz = repos.session.timezone
        today = day_of(now, tz)
        movements = repos.billing.open_transits_for_bond(bond.id)
        detail = {
            **bond.to_dict(),
            "state": "expired" if bond.expired_at(now) else bond.state.value,
            "trader": repos.traders.get(bond.trader_id).code,
            "available": bond.available().format(symbol="$"),
            "days_left": (day_of(bond.valid_until, tz) - today).days,
            "usable": bond.is_usable_at(now),
            "open_transits": len(movements),
            "overdue_transits": sum(1 for movement in movements if movement.is_overdue(now)),
            "transits": [movement.to_dict() for movement in movements],
        }
    return emit_payload(ctx, {**detail, "bond": bond.reference, "rows": [detail]}, title="bond")


@bonds_group.command("defer")
@click.option("--bond", "bond_reference", required=True)
@click.option("--declaration", "number", required=True)
@click.option("--amount", required=True, help="Duty being deferred.")
@click.option("--dry-run", is_flag=True, help="Defer the duty and undo it, so the report is real.")
@click.pass_context
def bond_defer(ctx: click.Context, bond_reference: str, number: str, amount: str, dry_run: bool) -> int:
    """Defer a declaration's duty against a bond."""
    app = app_of(ctx)
    with app.write() as repos:
        bond = repos.billing.require_by_reference(bond_reference)
        declaration = require_declaration(repos, number)
        service = BondService(repos)
        result = plan_or_apply(
            repos, dry_run, lambda: service.defer(bond.id, declaration.id, Money.parse(amount))
        )
    detail = result.bond.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(
        ctx,
        {"rows": [detail], "deferred": result.deferred.format(symbol="$")},
        title="bond",
    )


@bonds_group.command("settle")
@click.option("--bond", "bond_reference", required=True)
@click.option("--amount", required=True)
@click.option("--dry-run", is_flag=True, help="Settle the bond and undo it, so the report is real.")
@click.pass_context
def bond_settle(ctx: click.Context, bond_reference: str, amount: str, dry_run: bool) -> int:
    """Release room on a bond once deferred duty has been paid."""
    app = app_of(ctx)
    with app.write() as repos:
        bond = repos.billing.require_by_reference(bond_reference)
        service = BondService(repos)
        settled = plan_or_apply(repos, dry_run, lambda: service.settle(bond.id, Money.parse(amount)))
    detail = settled.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "bond": settled.reference}, title="bond")


@bonds_group.command("adjust")
@click.option("--bond", "bond_reference", required=True, help="The bond reference.")
@click.option("--limit", default=None, help="The new limit.")
@click.option("--valid-until", default=None, help="The new expiry, as an ISO-8601 instant.")
@click.option("--reason", required=True, help="Why the bond is being changed.")
@click.option("--dry-run", is_flag=True, help="Adjust the bond and undo it, so the report is real.")
@click.pass_context
def bond_adjust(
    ctx: click.Context,
    bond_reference: str,
    limit: str | None,
    valid_until: str | None,
    reason: str,
    dry_run: bool,
) -> int:
    """Change a bond's limit or expiry, never below what is already deferred."""
    app = app_of(ctx)
    with app.write() as repos:
        bond = repos.billing.require_by_reference(bond_reference)
        service = BondService(repos)
        adjusted = plan_or_apply(
            repos,
            dry_run,
            lambda: service.adjust(
                bond.id,
                limit=Money.parse(limit) if limit else None,
                valid_until=parse_instant(valid_until) if valid_until else None,
                reason=reason,
            ),
        )
    detail = adjusted.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "bond": adjusted.id}, title="bond")


@bonds_group.command("expire")
@click.option("--dry-run", is_flag=True, help="Expire the bonds and undo it, so the report is real.")
@click.pass_context
def bond_expire(ctx: click.Context, dry_run: bool) -> int:
    """Expire every bond whose validity has passed."""
    app = app_of(ctx)
    with app.write() as repos:
        service = BondService(repos)
        expired = plan_or_apply(repos, dry_run, service.sweep_expired_bonds)
    rows = [bond.to_dict() for bond in expired]
    return emit_payload(ctx, {"rows": rows, "expired": len(rows)}, title="bonds expired")


from dutyloom.cli.commands.bond_close import register_bond_close  # noqa: E402

register_bond_close(bonds_group)
