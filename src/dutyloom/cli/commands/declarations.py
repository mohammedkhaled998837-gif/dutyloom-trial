"""``dutyloom declaration`` commands: the hire of the whole product."""

from __future__ import annotations

import click

from dutyloom.cli.common import (
    app_of,
    emit_partial,
    emit_payload,
    page_limit,
    plan_or_apply,
    require_declaration,
    require_trader,
)
from dutyloom.clock import day_of
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_code, require_reference
from dutyloom.ledger.balances import interest_for
from dutyloom.money import Money
from dutyloom.spec.enums import DeclarationState
from dutyloom.store.declarations_repo import DeclarationFilter


@click.group(name="declaration")
def declarations_group() -> None:
    """Raise, lodge and release customs declarations."""


@declarations_group.command("create")
@click.option("--number", required=True, help="Declaration number, unique.")
@click.option("--shipment", "shipment_reference", required=True)
@click.option("--currency", required=True, help="Currency the invoice is in.")
@click.option("--freight", default="0", show_default=True, help="Freight cost in that currency.")
@click.option("--insurance", default="0", show_default=True)
@click.option("--other-costs", default="0", show_default=True)
@click.option("--notes", default=None)
@click.option("--dry-run", is_flag=True, help="Open the draft and undo it, so the report is real.")
@click.pass_context
def declaration_create(
    ctx: click.Context,
    number: str,
    shipment_reference: str,
    currency: str,
    freight: str,
    insurance: str,
    other_costs: str,
    notes: str | None,
    dry_run: bool,
) -> int:
    """Open a draft declaration against a shipment."""
    app = app_of(ctx)
    with app.write() as repos:
        shipment = repos.shipments.require_by_reference(
            require_reference(shipment_reference, field="shipment reference")
        )
        service = DeclarationService(repos)
        declaration = plan_or_apply(
            repos,
            dry_run,
            lambda: service.create(
                number=number,
                shipment_id=shipment.id,
                currency=currency,
                freight=Money.parse(freight),
                insurance=Money.parse(insurance),
                other_costs=Money.parse(other_costs),
                notes=notes,
            ),
        )
    detail = declaration.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": declaration.number}, title="declaration")


@declarations_group.command("check")
@click.option("--declaration", "number", required=True)
@click.pass_context
def declaration_check(ctx: click.Context, number: str) -> int:
    """Answer every question lodgement will ask, before it asks them."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        result = DeclarationService(repos).checks(declaration.id)
    payload = result.to_dict()
    if not result.ready:
        return emit_partial(ctx, payload, title="declaration checks")
    return emit_payload(ctx, payload, title="declaration checks")


@declarations_group.command("preview")
@click.option("--declaration", "number", required=True)
@click.pass_context
def declaration_preview(ctx: click.Context, number: str) -> int:
    """What this declaration would be charged if it were lodged now."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        quote = DeclarationService(repos).preview(declaration.id)
    return emit_payload(ctx, quote.to_dict(), title="declaration quote")


@declarations_group.command("show")
@click.option("--declaration", "number", required=True)
@click.pass_context
def declaration_show(ctx: click.Context, number: str) -> int:
    """Show a declaration with its lines, assessments and payments."""
    app = app_of(ctx)
    with app.read() as repos:
        declaration = require_declaration(repos, number)
        payload = declaration.to_dict()
        payload["lines"] = [line.to_dict() for line in repos.declarations.lines(declaration.id)]
        payload["assessments"] = [
            assessment.to_dict() for assessment in repos.assessments.versions(declaration.id)
        ]
        current = repos.assessments.current_for_declaration(declaration.id)
        if current is not None:
            payload["assessment_lines"] = [line.to_dict() for line in repos.assessments.lines(current.id)]
            payload["allocated"] = Money(repos.assessments.allocated_total(current.id)).format(symbol="$")
            # What was abandoned on this declaration, and what of it came back: the
            # two questions a broker asks before calling a client about a debt.
            written = repos.write_offs.for_assessment(current.id)
            payload["write_offs"] = [row.to_dict() for row in written]
            payload["written_off"] = Money(repos.write_offs.unrecovered_for(current.id)).format(symbol="$")
            payload["recovered"] = Money(
                repos.write_offs.total_for(current.id) - repos.write_offs.unrecovered_for(current.id)
            ).format(symbol="$")
            # What waiting has cost on this file, at the configured late rate. Reported
            # only: the ledger has no row for it, so it is shown beside the balance.
            due_on = day_of(declaration.lodged_at or declaration.created_at, repos.session.timezone)
            payload["interest"] = interest_for(repos, current, due_on=due_on).format(symbol="$")
            # The decisions behind that figure, newest last, so a zero can be explained.
            payload["interest_waivers"] = [
                waiver.to_dict() for waiver in repos.waivers.for_declaration(declaration.id)
            ]
    return emit_payload(ctx, {"rows": [payload], "declaration": declaration.number}, title="declaration")


@declarations_group.command("list")
@click.option("--trader", "trader_code", default=None)
@click.option("--state", type=click.Choice([state.value for state in DeclarationState]), default=None)
@click.option("--limit", type=int, default=None, help="Rows per page (default: --page-size).")
@click.option("--offset", type=int, default=0, show_default=True)
@click.pass_context
def declaration_list(
    ctx: click.Context,
    trader_code: str | None,
    state: str | None,
    limit: int,
    offset: int,
) -> int:
    """List declarations, newest first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
        rows = repos.declarations.all(
            DeclarationFilter(
                trader_id=trader_id,
                state=DeclarationState.parse(state, field="state") if state else None,
                limit=page_limit(ctx, limit),
                offset=offset,
            )
        )
    return emit_payload(
        ctx,
        {"rows": [declaration.to_dict() for declaration in rows], "count": len(rows)},
        title="declarations",
    )


__all__ = ["declarations_group"]


# The lifecycle commands live in their own module; the group is the same.
from dutyloom.cli.commands.declaration_lifecycle import register_lifecycle  # noqa: E402
from dutyloom.cli.commands.declaration_money import register_money_actions  # noqa: E402

register_lifecycle(declarations_group)
register_money_actions(declarations_group)

from dutyloom.cli.commands.declaration_lines import register_lines  # noqa: E402

register_lines(declarations_group)

import dutyloom.cli.commands.declaration_copies  # noqa: E402,F401
from dutyloom.cli.commands.declaration_batch import (  # noqa: E402,F401
    declaration_lodge_batch,
    declaration_release_batch,
)
from dutyloom.cli.commands.declaration_documents import (  # noqa: E402,F401
    declaration_attach,
    declaration_copy_documents,
    declaration_detach,
    declaration_documents,
)
from dutyloom.cli.commands.declaration_find import declaration_find  # noqa: E402,F401
from dutyloom.cli.commands.declaration_summary import declaration_summary  # noqa: E402,F401
