"""``dutyloom tariff`` commands: the schedule itself."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.domain.validation import require_code, require_description
from dutyloom.money import Money
from dutyloom.rates import Rate
from dutyloom.spec.enums import DutyBasis
from dutyloom.spec.tariff import HeadingDraft
from dutyloom.store.quotas_repo import QuotaFilter
from dutyloom.store.tariff_repo import HeadingFilter


@click.group(name="tariff")
def tariff_group() -> None:
    """Add and inspect tariff headings."""


def _require_rates(basis_parsed: DutyBasis, ad_valorem: str | None, specific: str | None) -> None:
    # A missing rate used to be stored as zero, which is the same row an exemption is: a shipment
    # worth ten thousand was cleared for nothing and nothing said so (defect 18). The rate the
    # basis needs is now asked for, and an exemption is written as one.
    needs_rate = basis_parsed in {DutyBasis.AD_VALOREM, DutyBasis.COMPOUND_MAX, DutyBasis.COMPOUND_MIN}
    needs_amount = basis_parsed in {DutyBasis.SPECIFIC, DutyBasis.COMPOUND_MAX, DutyBasis.COMPOUND_MIN}
    if needs_rate and ad_valorem is None:
        raise click.UsageError(
            f"a {basis_parsed.value} heading needs --ad-valorem: write 0% when the heading is an exemption"
        )
    if needs_amount and specific is None:
        raise click.UsageError(
            f"a {basis_parsed.value} heading needs --specific: write 0 when the heading is a free one"
        )


@tariff_group.command("add")
@click.option("--code", required=True, help="Heading code, unique in the schedule.")
@click.option("--description", required=True)
@click.option("--unit", required=True, help="Unit of quantity, e.g. kg, pcs, l.")
@click.option(
    "--basis",
    type=click.Choice([basis.value for basis in DutyBasis]),
    required=True,
    help="How the heading turns value and quantity into duty.",
)
@click.option(
    "--ad-valorem",
    default=None,
    help="Rate, e.g. 12.5%. Required for an ad valorem heading; write 0% for an exemption.",
)
@click.option(
    "--specific",
    default=None,
    help="Amount per unit. Required for a specific heading; write 0 for a free one.",
)
@click.option("--min-duty", default=None, help="Minimum duty per line.")
@click.option("--max-duty", default=None, help="Maximum duty per line.")
@click.option("--de-minimis", default=None, help="Value at or below which no duty is charged.")
@click.option("--restricted", is_flag=True, help="Goods need an import licence.")
@click.option("--licence-authority", default=None, help="Authority issuing the licence.")
@click.option("--dry-run", is_flag=True, help="Add the heading and undo it, so the report is real.")
@click.pass_context
def tariff_add(
    ctx: click.Context,
    code: str,
    description: str,
    unit: str,
    basis: str,
    ad_valorem: str | None,
    specific: str | None,
    min_duty: str | None,
    max_duty: str | None,
    de_minimis: str | None,
    restricted: bool,
    licence_authority: str | None,
    dry_run: bool,
) -> int:
    """Add one heading to the schedule."""
    app = app_of(ctx)
    basis_parsed = DutyBasis.parse(basis, field="duty basis")
    _require_rates(basis_parsed, ad_valorem, specific)
    # A restricted heading needs an authority; the writer refuses one without it, so the rule
    # is not repeated here.
    draft = HeadingDraft(
        code=require_code(code, field="heading code"),
        description=require_description(description),
        unit=require_code(unit, field="unit"),
        basis=basis_parsed,
        ad_valorem_rate=Rate.parse(ad_valorem or "0"),
        specific_rate=Money.parse(specific or "0"),
        min_duty=Money.parse(min_duty) if min_duty else None,
        max_duty=Money.parse(max_duty) if max_duty else None,
        restricted=restricted,
        licence_authority=licence_authority,
        de_minimis=Money.parse(de_minimis) if de_minimis else None,
    )
    with app.write() as repos:
        heading = plan_or_apply(repos, dry_run, lambda: repos.tariff.create(draft))
    detail = heading.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "heading": heading.code}, title="heading")


@tariff_group.command("list")
@click.option("--basis", type=click.Choice([basis.value for basis in DutyBasis]), default=None)
@click.option("--restricted", is_flag=True, help="Only restricted headings.")
@click.option("--text", default=None, help="Substring match on code or description.")
@click.option("--limit", type=int, default=50, show_default=True)
@click.option("--offset", type=int, default=0, show_default=True)
@click.pass_context
def tariff_list(
    ctx: click.Context,
    basis: str | None,
    restricted: bool,
    text: str | None,
    limit: int,
    offset: int,
) -> int:
    """List headings in the schedule."""
    app = app_of(ctx)
    spec = HeadingFilter(
        basis=DutyBasis.parse(basis, field="duty basis") if basis else None,
        restricted=True if restricted else None,
        text=text,
        limit=limit,
        offset=offset,
    )
    with app.read() as repos:
        rows = repos.tariff.all(spec)
    return emit_payload(
        ctx, {"rows": [heading.to_dict() for heading in rows], "count": len(rows)}, title="headings"
    )


@tariff_group.command("show")
@click.argument("code")
@click.pass_context
def tariff_show(ctx: click.Context, code: str) -> int:
    """Show one heading, with its quotas."""
    app = app_of(ctx)
    with app.read() as repos:
        heading = repos.tariff.require_by_code(require_code(code, field="heading code"))
        payload = heading.to_dict()
        payload["quotas"] = [
            quota.to_dict() for quota in repos.quotas.all(QuotaFilter(heading_id=heading.id))
        ]
    return emit_payload(ctx, {"rows": [payload], "heading": heading.code}, title="heading")


@tariff_group.command("set-duty")
@click.argument("code")
@click.option("--ad-valorem", default=None, help="New ad valorem rate, e.g. 15%.")
@click.option("--specific", default=None, help="New specific rate per unit.")
@click.option("--basis", type=click.Choice([basis.value for basis in DutyBasis]))
@click.option("--min-duty", help="New minimum duty per line.")
@click.option("--max-duty", help="New maximum duty per line.")
@click.option("--de-minimis", help="New threshold for exemption.")
@click.option("--restricted", is_flag=True, help="Mark the heading restricted.")
@click.option(
    "--confirm-free",
    is_flag=True,
    help="Set a heading that charges a rate to 0%, which is what an exemption looks like.",
)
@click.option("--dry-run", is_flag=True, help="Change the terms and undo it, so the report is real.")
@click.pass_context
def tariff_set_duty(
    ctx: click.Context,
    code: str,
    ad_valorem: str | None,
    specific: str | None,
    basis: str | None,
    min_duty: str | None,
    max_duty: str | None,
    de_minimis: str | None,
    restricted: bool,
    confirm_free: bool,
    dry_run: bool,
) -> int:
    """Change a heading's duty terms."""
    app = app_of(ctx)
    with app.write() as repos:
        heading = repos.tariff.require_by_code(require_code(code, field="heading code"))
        parsed = DutyBasis.parse(basis, field="duty basis") if basis else heading.basis
        if parsed != heading.basis:
            _require_rates(parsed, ad_valorem, specific)
        # Making a heading free is a decision, not a typo to be discovered by the next shipment:
        # a rate that was charged and is now zero has to be asked for by name (defect 18).
        going_free = (
            heading.ad_valorem_rate.basis_points > 0
            and ad_valorem is not None
            and Rate.parse(ad_valorem).basis_points == 0
        )
        if going_free and not confirm_free:
            raise click.UsageError(
                "this heading charges a rate and you are setting it to 0%: pass --confirm-free to do it"
            )
        updated = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.tariff.update_duty(
                heading.id,
                ad_valorem_rate_bp=Rate.parse(ad_valorem).basis_points if ad_valorem else None,
                specific_rate_cents=Money.parse(specific).cents if specific else None,
                restricted=True if restricted else None,
                basis=parsed,
                min_duty_cents=Money.parse(min_duty).cents if min_duty else None,
                max_duty_cents=Money.parse(max_duty).cents if max_duty else None,
                de_minimis_cents=Money.parse(de_minimis).cents if de_minimis else None,
            ),
        )
    detail = updated.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "heading": updated.code}, title="heading")


from dutyloom.cli.commands.tariff_quote import register_tariff_quote  # noqa: E402

register_tariff_quote(tariff_group)
