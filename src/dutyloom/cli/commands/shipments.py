"""``dutyloom shipment`` commands."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_trader
from dutyloom.clock import parse_instant
from dutyloom.domain.shipments import ShipmentService
from dutyloom.domain.validation import require_code, require_port, require_reference
from dutyloom.spec.enums import ShipmentMode, ShipmentStatus
from dutyloom.spec.shipments import ShipmentDraft
from dutyloom.store.declarations_repo import DeclarationFilter
from dutyloom.store.shipments_repo import ShipmentFilter


@click.group(name="shipment")
def shipments_group() -> None:
    """Record shipments and their progress."""


@shipments_group.command("add")
@click.option("--reference", required=True, help="Carrier or house reference, unique.")
@click.option("--trader", "trader_code", required=True, help="Trader the goods belong to.")
@click.option(
    "--mode",
    type=click.Choice([mode.value for mode in ShipmentMode]),
    required=True,
)
@click.option("--port", required=True, help="Port or airport code of arrival.")
@click.option("--arrival", required=True, help="ISO-8601 arrival instant with an offset.")
@click.option("--carrier", default=None)
@click.option("--vessel", default=None)
@click.option("--dry-run", is_flag=True, help="Record the shipment and undo it, so the report is real.")
@click.pass_context
def shipment_add(
    ctx: click.Context,
    reference: str,
    trader_code: str,
    mode: str,
    port: str,
    arrival: str,
    carrier: str | None,
    vessel: str | None,
    dry_run: bool,
) -> int:
    """Record an arriving shipment."""
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(trader_code, field="trader code"))
        shipment = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.shipments.create(
                ShipmentDraft(
                    reference=require_reference(reference, field="shipment reference"),
                    trader_id=trader.id,
                    mode=ShipmentMode.parse(mode, field="shipment mode"),
                    port_code=require_port(port),
                    arrival_at=parse_instant(arrival),
                    carrier=carrier,
                    vessel=vessel,
                )
            ),
        )
    detail = shipment.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "shipment": shipment.reference}, title="shipment")


@shipments_group.command("list")
@click.option("--trader", "trader_code", default=None)
@click.option("--status", type=click.Choice([status.value for status in ShipmentStatus]), default=None)
@click.option("--limit", type=int, default=50, show_default=True)
@click.option(
    "--due-within",
    type=click.IntRange(min=0),
    default=None,
    help="Only shipments due in the next N days, today included.",
)
@click.pass_context
def shipment_list(
    ctx: click.Context,
    trader_code: str | None,
    status: str | None,
    limit: int,
    due_within: int | None,
) -> int:
    """List shipments, newest arrival first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
        rows = repos.shipments.all(
            ShipmentFilter(
                trader_id=trader_id,
                status=ShipmentStatus.parse(status, field="status") if status else None,
                limit=limit,
            )
        )
        today = repos.today()
        if due_within is not None:
            # Due soon means not yet arrived: a shipment already at the port is not something
            # the desk can prepare for, and an overdue one is somebody else's problem.
            rows = [
                shipment
                for shipment in rows
                if not shipment.has_arrived and 0 <= shipment.days_to_arrival(today) <= due_within
            ]
        payload_rows = [
            {**shipment.to_dict(), "days_to_arrival": shipment.days_to_arrival(today)} for shipment in rows
        ]
    return emit_payload(ctx, {"rows": payload_rows, "count": len(payload_rows)}, title="shipments")


@shipments_group.command("arrive")
@click.argument("reference")
@click.option("--dry-run", is_flag=True, help="Mark it arrived and undo it, so the report is real.")
@click.pass_context
def shipment_arrive(ctx: click.Context, reference: str, dry_run: bool) -> int:
    """Mark a shipment as arrived at the port."""
    app = app_of(ctx)
    with app.write() as repos:
        shipment = repos.shipments.require_by_reference(reference)
        arrived = plan_or_apply(
            repos, dry_run, lambda: repos.shipments.set_status(shipment.id, ShipmentStatus.ARRIVED)
        )
    detail = arrived.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "shipment": arrived.reference}, title="shipment")


@shipments_group.command("reschedule")
@click.argument("reference")
@click.option("--arrival", required=True, help="New ISO-8601 arrival instant with an offset.")
@click.option("--dry-run", is_flag=True, help="Move it and undo it, so the report is real.")
@click.pass_context
def shipment_reschedule(ctx: click.Context, reference: str, arrival: str, dry_run: bool) -> int:
    """Move a shipment's arrival date when the vessel is late."""
    app = app_of(ctx)
    with app.write() as repos:
        shipment = repos.shipments.require_by_reference(reference)
        service = ShipmentService(repos)
        moved = plan_or_apply(repos, dry_run, lambda: service.reschedule(shipment.id, arrival=arrival))
    detail = moved.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "shipment": moved.reference, "rows": [detail]}, title="shipment")


@shipments_group.command("show")
@click.argument("reference")
@click.pass_context
def shipment_show(ctx: click.Context, reference: str) -> int:
    """Show a shipment with the declarations raised against it."""
    app = app_of(ctx)
    with app.read() as repos:
        shipment = repos.shipments.require_by_reference(reference)
        declarations = repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None))
        payload = shipment.to_dict()
        payload["declarations"] = [
            {"number": declaration.number, "state": declaration.state.value} for declaration in declarations
        ]
        payload["declarations_count"] = len(declarations)
    return emit_payload(ctx, {"rows": [payload], "shipment": shipment.reference}, title="shipment")


@shipments_group.command("cancel")
@click.argument("reference")
@click.option("--reason", required=True, help="Why the consignment is not coming.")
@click.option("--dry-run", is_flag=True, help="Cancel it and undo it, so the report is real.")
@click.pass_context
def shipment_cancel(ctx: click.Context, reference: str, reason: str, dry_run: bool) -> int:
    """Record that a consignment will not arrive."""
    app = app_of(ctx)
    with app.write() as repos:
        shipment = repos.shipments.require_by_reference(reference.strip())
        service = ShipmentService(repos)
        cancelled = plan_or_apply(repos, dry_run, lambda: service.cancel(shipment.id, reason=reason))
    detail = cancelled.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(
        ctx,
        {**detail, "shipment": cancelled.reference, "rows": [detail]},
        title="shipment cancelled",
    )


@shipments_group.command("history")
@click.argument("reference")
@click.option("--limit", type=int, default=200, show_default=True)
@click.pass_context
def shipment_history(ctx: click.Context, reference: str, limit: int) -> int:
    """Everything that happened to one consignment, oldest first."""
    app = app_of(ctx)
    with app.read() as repos:
        shipment = repos.shipments.require_by_reference(reference.strip())
        payload = ShipmentService(repos).history(shipment.id, limit=limit)
    return emit_payload(ctx, {**payload, "rows": payload["events"]}, title="shipment history")


@shipments_group.command("manifest")
@click.argument("reference")
@click.pass_context
def shipment_manifest(ctx: click.Context, reference: str) -> int:
    """What is on the consignment, folded by heading."""
    app = app_of(ctx)
    with app.read() as repos:
        shipment = repos.shipments.require_by_reference(reference.strip())
        payload = ShipmentService(repos).manifest(shipment.id)
    return emit_payload(ctx, payload, title="shipment manifest")


@shipments_group.command("declarations")
@click.argument("reference")
@click.pass_context
def shipment_declarations(ctx: click.Context, reference: str) -> int:
    """The declarations raised against one consignment."""
    app = app_of(ctx)
    with app.read() as repos:
        shipment = repos.shipments.require_by_reference(reference.strip())
        payload = ShipmentService(repos).declarations(shipment.id)
    return emit_payload(ctx, payload, title="shipment declarations")


from dutyloom.cli.commands.shipment_close import register_shipment_close  # noqa: E402

register_shipment_close(shipments_group)

from dutyloom.cli.commands.shipment_file import register_shipment_file  # noqa: E402

register_shipment_file(shipments_group)
