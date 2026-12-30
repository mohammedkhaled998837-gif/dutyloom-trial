"""``dutyloom licence`` commands: permission to import restricted headings."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_trader
from dutyloom.domain.licences import LicenceService
from dutyloom.domain.validation import require_code, require_period, require_reference
from dutyloom.spec.licences import LicenceDraft


@click.group(name="licence")
def licences_group() -> None:
    """Register import licences for restricted headings."""


@licences_group.command("add")
@click.option("--trader", "trader_code", required=True)
@click.option("--heading", "heading_code", required=True)
@click.option("--authority", required=True)
@click.option("--reference", required=True, help="Licence number issued by the authority.")
@click.option("--from", "valid_from", required=True, help="First day the licence is valid.")
@click.option("--to", "valid_to", required=True, help="Last day the licence is valid.")
@click.option("--dry-run", is_flag=True, help="Register the licence and undo it, so the report is real.")
@click.pass_context
def licence_add(
    ctx: click.Context,
    trader_code: str,
    heading_code: str,
    authority: str,
    reference: str,
    valid_from: str,
    valid_to: str,
    dry_run: bool,
) -> int:
    """Register a licence held by a trader for a restricted heading."""
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(trader_code, field="trader code"))
        heading = repos.tariff.require_by_code(require_code(heading_code, field="heading code"))
        licence = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.licences.create(
                LicenceDraft(
                    trader_id=trader.id,
                    heading_id=heading.id,
                    authority=authority,
                    reference=require_reference(reference, field="licence reference"),
                    period=require_period(valid_from, valid_to),
                )
            ),
        )
    detail = licence.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "licence": licence.reference}, title="licence")


@licences_group.command("show")
@click.option("--licence", "licence_id", required=True)
@click.pass_context
def licence_show(ctx: click.Context, licence_id: str) -> int:
    """One licence with its trader, heading and days left."""
    app = app_of(ctx)
    with app.read() as repos:
        file = LicenceService(repos).file_for(licence_id)
    detail = file.to_dict()
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="licence")


@licences_group.command("extend")
@click.option("--licence", "licence_id", required=True)
@click.option("--to", "valid_to", required=True, help="The new last day the authority issued.")
@click.option("--dry-run", is_flag=True, help="Extend the licence and undo it, so the report is real.")
@click.pass_context
def licence_extend(ctx: click.Context, licence_id: str, valid_to: str, dry_run: bool) -> int:
    """Move a licence's last day forward when the authority reissues it."""
    app = app_of(ctx)
    with app.write() as repos:
        service = LicenceService(repos)
        file = plan_or_apply(repos, dry_run, lambda: service.extend(licence_id, valid_to=valid_to))
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "licence": file.licence.reference, "rows": [detail]}, title="licence")


@licences_group.command("revoke")
@click.option("--licence", "licence_id", required=True)
@click.option("--reason", required=True, help="Why the authority took it back.")
@click.option("--dry-run", is_flag=True, help="Revoke the licence and undo it, so the report is real.")
@click.pass_context
def licence_revoke(ctx: click.Context, licence_id: str, reason: str, dry_run: bool) -> int:
    """Record that the authority took a licence back before its period ended."""
    app = app_of(ctx)
    with app.write() as repos:
        service = LicenceService(repos)
        file = plan_or_apply(repos, dry_run, lambda: service.revoke(licence_id, reason=reason))
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "licence": file.licence.reference, "rows": [detail]}, title="licence")


@licences_group.command("renew")
@click.option("--licence", "licence_id", required=True)
@click.option("--reference", required=True, help="The new licence number the authority issued.")
@click.option("--from", "valid_from", required=True, help="First day the new licence is valid.")
@click.option("--to", "valid_to", required=True, help="Last day the new licence is valid.")
@click.option("--dry-run", is_flag=True, help="Renew the licence and undo it, so the report is real.")
@click.pass_context
def licence_renew(
    ctx: click.Context,
    licence_id: str,
    reference: str,
    valid_from: str,
    valid_to: str,
    dry_run: bool,
) -> int:
    """Issue a licence again on the new reference the authority gave."""
    app = app_of(ctx)
    with app.write() as repos:
        service = LicenceService(repos)
        file = plan_or_apply(
            repos,
            dry_run,
            lambda: service.renew(licence_id, reference=reference, valid_from=valid_from, valid_to=valid_to),
        )
    detail = file.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(
        ctx, {**detail, "licence": file.licence.reference, "rows": [detail]}, title="licence renewed"
    )


@licences_group.command("expiring")
@click.option("--within-days", type=int, default=30, show_default=True)
@click.pass_context
def licence_expiring(ctx: click.Context, within_days: int) -> int:
    """Licences that lapse within the window, soonest first."""
    app = app_of(ctx)
    with app.read() as repos:
        files = LicenceService(repos).expiring(within_days=within_days)
    rows = [file.to_dict() for file in files]
    return emit_payload(
        ctx,
        {"rows": rows, "count": len(rows), "lapsed": sum(1 for file in files if file.expired)},
        title="licences expiring",
    )


@licences_group.command("list")
@click.option("--trader", "trader_code", default=None)
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def licence_list(ctx: click.Context, trader_code: str | None, limit: int) -> int:
    """List licences, latest expiry first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
        licences = repos.licences.all(trader_id, limit=limit)
    return emit_payload(
        ctx,
        {"rows": [licence.to_dict() for licence in licences], "count": len(licences)},
        title="licences",
    )


@licences_group.command("usage")
@click.option("--licence", "licence_id", required=True)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def licence_usage(ctx: click.Context, licence_id: str, limit: int) -> int:
    """One licence with the declarations that cleared under it."""
    app = app_of(ctx)
    with app.read() as repos:
        payload = LicenceService(repos).usage(licence_id, limit=limit)
    return emit_payload(ctx, {**payload, "licence": licence_id}, title="licence usage")


from dutyloom.cli.commands.licence_find import register_licence_find  # noqa: E402

register_licence_find(licences_group)
