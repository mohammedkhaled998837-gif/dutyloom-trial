"""``dutyloom config``: the settings that change money, and the schema version."""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply
from dutyloom.cli.context import AppContext
from dutyloom.domain.context import Repos
from dutyloom.money import Money
from dutyloom.rates import Rate


@click.group(name="config")
def config_group() -> None:
    """Show and change assessment settings."""


def settings_payload(app: AppContext, repos: Repos) -> dict[str, object]:
    """The settings view, shared by ``show`` and by every setter."""
    assessment = repos.settings.assessment_settings()
    drawback = repos.settings.drawback_settings()
    write_off_limit = repos.settings.write_off_limit()
    raw = repos.settings.all()
    return {
        "write_off_limit": write_off_limit.format(symbol="$"),
        "rows": [{"key": key, "value": value} for key, value in raw.items()],
        "tax_rate": assessment.tax_rate.format(),
        "fee_per_line": assessment.fee_per_line.format(symbol="$"),
        "drawback_rate": drawback.claim_rate.format(),
        "drawback_window_days": drawback.window_days,
        "hold_review_days": repos.settings.hold_review_days(),
        "lodgement_window_days": repos.settings.lodgement_window_days(),
        "required_documents": list(repos.settings.required_document_kinds()),
        "heading_documents": {
            heading: list(kinds) for heading, kinds in repos.settings.heading_document_kinds().items()
        },
        "late_interest_rate": repos.settings.late_interest_rate().format(),
        "late_grace_days": repos.settings.late_grace_days(),
        "schema_version": app.schema_version(),
        "database": str(app.settings.db_path),
    }


@config_group.command("show")
@click.pass_context
def config_show(ctx: click.Context) -> int:
    """Show the current settings and the schema version."""
    app = app_of(ctx)
    with app.read() as repos:
        payload = settings_payload(app, repos)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-tax-rate")
@click.argument("rate")
@click.option("--dry-run", is_flag=True, help="Set the rate and undo it, so the report is real.")
@click.pass_context
def config_set_tax_rate(ctx: click.Context, rate: str, dry_run: bool) -> int:
    """Set the tax rate applied to customs value plus duty."""
    app = app_of(ctx)
    parsed = Rate.parse(rate)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            repos.settings.set_tax_rate(parsed)
            return settings_payload(app, repos)

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-fee")
@click.argument("amount")
@click.option("--dry-run", is_flag=True, help="Set the fee and undo it, so the report is real.")
@click.pass_context
def config_set_fee(ctx: click.Context, amount: str, dry_run: bool) -> int:
    """Set the flat fee charged per assessed line."""
    app = app_of(ctx)
    parsed = Money.parse(amount)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            repos.settings.set_fee_per_line(parsed)
            return settings_payload(app, repos)

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-late-interest")
@click.option("--rate", required=True, help="Annual rate on late duty, e.g. 12%.")
@click.option("--grace-days", type=int, default=0, show_default=True, help="Days before it starts.")
@click.option("--dry-run", is_flag=True, help="Set the interest and undo it, so the report is real.")
@click.pass_context
def config_set_late_interest(ctx: click.Context, rate: str, grace_days: int, dry_run: bool) -> int:
    """Set the annual rate reported as interest on duty paid late."""
    if grace_days < 0:
        raise click.BadParameter("grace-days cannot be negative", param_hint="--grace-days")
    app = app_of(ctx)
    parsed = Rate.parse(rate)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            repos.settings.set_late_interest(rate=parsed, grace_days=grace_days)
            return settings_payload(app, repos)

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-hold-review")
@click.option("--days", type=int, required=True, help="Days a hold may run before review.")
@click.option("--dry-run", is_flag=True, help="Set the days and undo it, so the report is real.")
@click.pass_context
def config_set_hold_review(ctx: click.Context, days: int, dry_run: bool) -> int:
    """Set how long an inspection hold may run before it counts as overdue."""
    if days < 1:
        raise click.BadParameter("days has to be at least 1", param_hint="--days")
    app = app_of(ctx)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            repos.settings.set_hold_review_days(days)
            return settings_payload(app, repos)

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-lodgement-window")
@click.option("--days", type=int, required=True, help="Days after arrival to lodge within; 0 for none.")
@click.option("--dry-run", is_flag=True, help="Set the window and undo it, so the report is real.")
@click.pass_context
def config_set_lodgement_window(ctx: click.Context, days: int, dry_run: bool) -> None:
    """Set how long after arrival a declaration may still be lodged."""
    app = app_of(ctx)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            repos.settings.set_lodgement_window_days(days)
            return settings_payload(app, repos)

        payload = plan_or_apply(repos, dry_run, apply)
    emit_payload(ctx, payload, title="settings")


@config_group.command("set-write-off-limit")
@click.argument("amount")
@click.option("--dry-run", is_flag=True, help="Set the limit and undo it, so the report is real.")
@click.pass_context
def config_set_write_off_limit(ctx: click.Context, amount: str, dry_run: bool) -> int:
    """Set the amount above which abandoning a balance needs a second approval."""
    app = app_of(ctx)
    parsed = Money.parse(amount)
    with app.write() as repos:
        plan_or_apply(repos, dry_run, lambda: repos.settings.set_write_off_limit(parsed))
    row = {"write_off_limit": parsed.format(symbol="$")}
    return emit_payload(ctx, {"rows": [row]}, title="settings")


@config_group.command("set-drawback")
@click.option("--rate", required=True, help="Share of duty refundable, e.g. 99%.")
@click.option("--window-days", type=int, required=True, help="Days a claim may be opened within.")
@click.option("--dry-run", is_flag=True, help="Set the terms and undo it, so the report is real.")
@click.pass_context
def config_set_drawback(ctx: click.Context, rate: str, window_days: int, dry_run: bool) -> int:
    """Set the drawback refund rate and claim window."""
    app = app_of(ctx)
    parsed = Rate.parse(rate)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            repos.settings.set_drawback(claim_rate=parsed, window_days=window_days)
            return settings_payload(app, repos)

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-required-documents")
@click.option("--kind", "kinds", multiple=True, help="A document kind lodgement must find; repeatable.")
@click.option("--dry-run", is_flag=True, help="Set the list and undo it, so the report is real.")
@click.pass_context
def config_set_required_documents(ctx: click.Context, kinds: tuple[str, ...], dry_run: bool) -> int:
    """Set which documents a declaration must be filed with before it is lodged."""
    app = app_of(ctx)
    with app.write() as repos:

        def apply() -> dict[str, object]:
            required = repos.settings.set_required_document_kinds(list(kinds))
            payload = settings_payload(app, repos)
            return {**payload, "rows": [{"kind": kind} for kind in required]}

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


@config_group.command("set-heading-documents")
@click.option("--heading", "heading_code", required=True, help="The tariff heading code.")
@click.option("--kind", "kinds", multiple=True, help="A document kind this heading needs; repeatable.")
@click.option("--dry-run", is_flag=True, help="Set the list and undo it, so the report is real.")
@click.pass_context
def config_set_heading_documents(
    ctx: click.Context, heading_code: str, kinds: tuple[str, ...], dry_run: bool
) -> int:
    """Set the documents one heading asks for on top of the regime's own list."""
    app = app_of(ctx)
    with app.write() as repos:
        heading = repos.tariff.require_by_code(heading_code.strip())

        def apply() -> dict[str, object]:
            saved = repos.settings.set_heading_document_kinds(heading.code, list(kinds))
            payload = settings_payload(app, repos)
            return {
                **payload,
                "rows": [{"heading": code, "kind": kind} for code in saved for kind in saved[code]],
            }

        payload = plan_or_apply(repos, dry_run, apply)
    return emit_payload(ctx, payload, title="settings")


from dutyloom.cli.commands.config_unset import register_config_unset  # noqa: E402

register_config_unset(config_group)
