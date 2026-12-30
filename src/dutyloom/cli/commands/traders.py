"""``dutyloom trader`` commands."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, page_limit, plan_or_apply, require_trader
from dutyloom.domain.traders import TraderCreditService
from dutyloom.domain.validation import (
    require_code,
    require_name,
    require_non_negative_int,
    require_notes,
)
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.spec.enums import TraderKind, TraderStatus
from dutyloom.spec.traders import TraderDraft
from dutyloom.store.traders_repo import TraderFilter


@click.group(name="trader")
def traders_group() -> None:
    """Register traders and move them between states."""


@traders_group.command("add")
@click.option("--code", required=True, help="Short trading code, unique per trader.")
@click.option("--name", required=True, help="Registered name.")
@click.option(
    "--kind",
    type=click.Choice([kind.value for kind in TraderKind]),
    default=TraderKind.IMPORTER.value,
    show_default=True,
)
@click.option("--tax-id", default=None, help="Tax registration number, if any.")
@click.option("--email", default=None, help="Contact address for notices.")
@click.option("--credit-terms-days", type=int, default=0, show_default=True)
@click.option("--notes", default=None)
@click.option("--dry-run", is_flag=True, help="Register the trader and undo it, so the report is real.")
@click.pass_context
def trader_add(
    ctx: click.Context,
    code: str,
    name: str,
    kind: str,
    tax_id: str | None,
    email: str | None,
    credit_terms_days: int,
    notes: str | None,
    dry_run: bool,
) -> int:
    """Register a new trader."""
    app = app_of(ctx)
    draft = TraderDraft(
        code=require_code(code),
        name=require_name(name),
        kind=TraderKind.parse(kind, field="trader kind"),
        tax_id=require_notes(tax_id),
        email=require_notes(email),
        credit_terms_days=require_non_negative_int(credit_terms_days, field="credit terms"),
        notes=require_notes(notes),
    )
    with app.write() as repos:
        trader = plan_or_apply(repos, dry_run, lambda: repos.traders.create(draft))
    detail = trader.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "trader": trader.code}, title="trader")


@traders_group.command("list")
@click.option("--status", type=click.Choice([status.value for status in TraderStatus]), default=None)
@click.option("--text", default=None, help="Substring match on code or name.")
@click.option("--limit", type=int, default=None, help="Rows per page (default: --page-size).")
@click.option("--offset", type=int, default=0, show_default=True)
@click.option("--sort", default="name", show_default=True)
@click.option("--desc", is_flag=True, help="Sort descending.")
@click.pass_context
def trader_list(
    ctx: click.Context,
    status: str | None,
    text: str | None,
    limit: int,
    offset: int,
    sort: str,
    desc: bool,
) -> int:
    """List traders."""
    app = app_of(ctx)
    spec = TraderFilter(
        status=TraderStatus.parse(status, field="status") if status else None,
        text=text,
        limit=page_limit(ctx, limit),
        offset=offset,
        sort=sort,
        direction="desc" if desc else "asc",
    )
    with app.read() as repos:
        rows = repos.traders.all(spec)
        total = repos.traders.count(spec)
    return emit_payload(
        ctx,
        {"rows": [trader.to_dict() for trader in rows], "count": len(rows), "total": total},
        title="traders",
    )


@traders_group.command("show")
@click.argument("code")
@click.pass_context
def trader_show(ctx: click.Context, code: str) -> int:
    """Show one trader by code."""
    app = app_of(ctx)
    with app.read() as repos:
        trader = require_trader(repos, require_code(code))
        payload = trader.to_dict()
        payload["licences"] = [licence.to_dict() for licence in repos.licences.all(trader.id)]
        payload["bonds"] = [bond.to_dict() for bond in repos.billing.bonds(trader.id)]
        payload["credit"] = TraderCreditService(repos).file_for(trader.id).to_dict()
    return emit_payload(ctx, {"rows": [payload], "trader": trader.code}, title="trader")


@traders_group.command("update")
@click.argument("code")
@click.option("--name", default=None)
@click.option("--email", default=None)
@click.option("--tax-id", default=None)
@click.option("--credit-terms-days", type=int, default=None)
@click.option("--notes", default=None)
@click.option("--dry-run", is_flag=True, help="Change the details and undo it, so the report is real.")
@click.pass_context
def trader_update(
    ctx: click.Context,
    code: str,
    name: str | None,
    email: str | None,
    tax_id: str | None,
    credit_terms_days: int | None,
    notes: str | None,
    dry_run: bool,
) -> int:
    """Change a trader's contact details."""
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(code))
        updated = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.traders.update_contact(
                trader.id,
                name=require_name(name) if name else None,
                email=require_notes(email),
                tax_id=require_notes(tax_id),
                credit_terms_days=(
                    require_non_negative_int(credit_terms_days, field="credit terms")
                    if credit_terms_days is not None
                    else None
                ),
                notes=require_notes(notes),
            ),
        )
    detail = updated.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "trader": updated.code}, title="trader")


@traders_group.command("duty")
@click.argument("code")
@click.pass_context
def trader_duty(ctx: click.Context, code: str) -> int:
    """Show a trader's outstanding duty, oldest first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader = require_trader(repos, require_code(code))
        outstanding = repos.assessments.outstanding(trader.id)
        rows = []
        for assessment in outstanding:
            # The same balance the ageing report reads, per charge, so a partial payment shows up
            # here as the smaller number it is. This used to add up `assessment.total` and call it
            # what the trader owed, so a payment of a dollar left the total where it was.
            balance = balance_for(repos, assessment)
            rows.append(
                {
                    "assessment": assessment.id,
                    "version": assessment.version,
                    "total": assessment.total.format(symbol="$"),
                    "allocated": balance.paid.format(symbol="$"),
                    "outstanding": balance.outstanding.format(symbol="$"),
                }
            )
        owed = repos.assessments.outstanding_total(trader.id)
    return emit_payload(
        ctx,
        {"rows": rows, "trader": trader.code, "outstanding_total": owed.format(symbol="$")},
        title="outstanding duty",
    )


__all__ = ["traders_group"]


from dutyloom.cli.commands.trader_balance import register_trader_balance  # noqa: E402
from dutyloom.cli.commands.trader_letters import register_letter_commands  # noqa: E402
from dutyloom.cli.commands.trader_statement import register_trader_statement  # noqa: E402

register_letter_commands(traders_group)
register_trader_balance(traders_group)
register_trader_statement(traders_group)

from dutyloom.cli.commands.trader_find import register_trader_find  # noqa: E402

register_trader_find(traders_group)


@traders_group.command("credit-limit")
@click.argument("code")
@click.option("--limit", default=None, help="The ceiling on duty owed at once.")
@click.option("--clear", is_flag=True, help="Trade without a ceiling.")
@click.option("--reason", default=None, help="Why the ceiling changed.")
@click.option("--dry-run", is_flag=True, help="Set the ceiling and undo it, so the report is real.")
@click.pass_context
def trader_credit_limit(
    ctx: click.Context, code: str, limit: str | None, clear: bool, reason: str | None, dry_run: bool
) -> int:
    """Set or clear the ceiling on the duty a trader may owe at once."""
    if clear and limit is not None:
        raise click.UsageError("give either --limit or --clear, not both")
    if not clear and limit is None:
        raise click.UsageError("give --limit to set a ceiling or --clear to remove one")
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(code))
        service = TraderCreditService(repos)
        credit = plan_or_apply(
            repos,
            dry_run,
            lambda: service.set_limit(
                trader.id,
                limit=None if clear else Money.parse(limit or ""),
                reason=reason,
            ),
        )
    detail = credit.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="trader credit")
