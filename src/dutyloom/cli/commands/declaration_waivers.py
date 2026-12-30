"""``dutyloom declaration`` interest waivers: stop, extend or lift one.

Split from the lifecycle commands because these three touch interest rather than the state machine:
waiving stops the charge, renewing moves its last day, and revoking puts the interest back. None of
them moves the declaration.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import (
    app_of,
    current_assessment,
    emit_payload,
    plan_or_apply,
    require_declaration,
)
from dutyloom.clock import parse_day


@click.command("waive-interest")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="Why the interest will not be charged.")
@click.option("--until", "until_text", default=None, help="Last day the waiver stands, as YYYY-MM-DD.")
@click.option("--dry-run", is_flag=True, help="Waive the interest and undo it, so the report is real.")
@click.pass_context
def declaration_waive_interest(
    ctx: click.Context, number: str, reason: str, until_text: str | None, dry_run: bool
) -> int:
    """Stop charging the interest a balance has run up, keeping the reason."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        waiver = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.waivers.waive(
                declaration_id=declaration.id,
                assessment_id=assessment.id,
                reason=reason,
                actor=repos.session.actor,
                expires_on=parse_day(until_text) if until_text else None,
            ),
        )
    detail = waiver.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": declaration.number}, title="interest waiver")


@click.command("renew-interest-waiver")
@click.option("--declaration", "number", required=True)
@click.option("--until", "until_text", required=True, help="The new last day, as YYYY-MM-DD.")
@click.option("--reason", required=True, help="Why the decision is being extended.")
@click.option("--dry-run", is_flag=True, help="Extend the waiver and undo it, so the report is real.")
@click.pass_context
def declaration_renew_interest_waiver(
    ctx: click.Context, number: str, until_text: str, reason: str, dry_run: bool
) -> int:
    """Move a waiver's last day forward, keeping the decision it belongs to."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        active = repos.waivers.require_active_for(assessment.id)
        waiver = plan_or_apply(
            repos,
            dry_run,
            lambda: repos.waivers.extend(active.id, until=parse_day(until_text), reason=reason),
        )
    detail = waiver.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": declaration.number}, title="interest waiver")


@click.command("revoke-interest-waiver")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="Why the waiver is being revoked.")
@click.option("--dry-run", is_flag=True, help="Revoke the waiver and undo it, so the report is real.")
@click.pass_context
def declaration_revoke_interest_waiver(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Put the interest back on a declaration whose waiver is being revoked."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        active = repos.waivers.require_active_for(assessment.id, what="revoke")
        waiver = plan_or_apply(repos, dry_run, lambda: repos.waivers.revoke(active.id, reason=reason))
    detail = waiver.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "declaration": declaration.number}, title="interest waiver")


def register_declaration_waivers(group: click.Group) -> None:
    """Attach the three interest-waiver commands to the declarations group."""
    for command in (
        declaration_waive_interest,
        declaration_renew_interest_waiver,
        declaration_revoke_interest_waiver,
    ):
        group.add_command(command)


__all__ = [
    "declaration_renew_interest_waiver",
    "declaration_revoke_interest_waiver",
    "declaration_waive_interest",
    "register_declaration_waivers",
]
