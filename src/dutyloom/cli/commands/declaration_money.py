"""Declaration money actions: abandon a balance, take it back, or waive its interest.

Split from the lifecycle commands (lodge, assess, amend, hold, clear, release, void) because
these five touch money rather than state: a write-off reduces what is owed, a recovery puts
part of it back, a restore undoes the abandonment, and the two waiver commands change what
the ledger is willing to charge. The state machine does not move when any of them runs.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, current_assessment, emit_payload, plan_or_apply, require_declaration
from dutyloom.clock import parse_instant
from dutyloom.domain.write_offs import WriteOffService
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ledger import balance_for
from dutyloom.money import Money
from dutyloom.spec.enums import PaymentMethod


@click.command("write-off")
@click.option("--declaration", "number", required=True)
@click.option("--amount", required=True, help="How much of the balance is abandoned.")
@click.option("--reason", required=True, help="Why this debt will not be collected.")
@click.option("--dry-run", is_flag=True, help="Show what would be abandoned, and write nothing.")
@click.option("--approved-by", default=None, help="Second actor, for an amount above the limit.")
@click.pass_context
def declaration_write_off(
    ctx: click.Context,
    number: str,
    amount: str,
    reason: str,
    dry_run: bool,
    approved_by: str | None,
) -> int:
    """Abandon an uncollectible balance, on the record."""
    app = app_of(ctx)
    if dry_run:
        with app.write() as repos:
            declaration = require_declaration(repos, number)
            assessment = current_assessment(repos, declaration)
            balance = balance_for(repos, assessment)
            requested = Money.parse(amount)
            fits = requested.cents <= balance.outstanding.cents
            with repos.session.savepoint():
                # The plan is the write-off, undone: a voided, disputed or held declaration, or
                # an amount above the limit with no second approval, refuses the dry run exactly
                # as it refuses the write. Only the amount verdict is reported rather than raised,
                # because "this is more than is owed" is the answer the preview exists to give.
                try:
                    written = WriteOffService(repos).write_off(
                        assessment.id,
                        amount=requested,
                        reason=reason,
                        approved_by=approved_by,
                    )
                except DutyloomError as exc:
                    if exc.code is ErrorCode.INVALID_MONEY and not fits:
                        written = None
                    else:
                        raise
            payload = {
                "declaration": number,
                "amount": requested.format(symbol="$"),
                "outstanding": balance.outstanding.format(symbol="$"),
                "would_leave": Money(max(0, balance.outstanding.cents - requested.cents)).format(symbol="$"),
                "fits": fits,
                "reason": reason,
                "approved_by": approved_by,
                "written": False,
                "would_write_off": None if written is None else written.to_dict(),
            }
        return emit_payload(ctx, {"rows": [payload]}, title="write-off preview")
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        written = WriteOffService(repos).write_off(
            assessment.id,
            amount=Money.parse(amount),
            reason=reason,
            approved_by=approved_by,
        )
    return emit_payload(ctx, {"rows": [written.to_dict()], "declaration": number}, title="write-off")


@click.command("recover")
@click.option("--declaration", "number", required=True)
@click.option("--amount", required=True, help="How much of the abandoned balance came in.")
@click.option("--method", type=click.Choice([m.value for m in PaymentMethod]), required=True)
@click.option("--received-at", required=True, help="ISO-8601 instant with an offset.")
@click.option("--reference", default=None, help="Bank reference for the money.")
@click.option("--dry-run", is_flag=True, help="Record the recovery and undo it, so the report is real.")
@click.pass_context
def declaration_recover(
    ctx: click.Context,
    number: str,
    amount: str,
    method: str,
    received_at: str,
    reference: str | None,
    dry_run: bool,
) -> int:
    """Record money for a debt that was written off, and shrink the write-off."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        service = WriteOffService(repos)
        written = plan_or_apply(
            repos,
            dry_run,
            lambda: service.recover(
                assessment.id,
                amount=Money.parse(amount),
                method=PaymentMethod.parse(method, field="payment method"),
                received_at=parse_instant(received_at),
                reference=reference,
            ),
        )
    row = written.to_dict()
    row["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [row], "declaration": number}, title="recovery")


@click.command("restore")
@click.option("--declaration", "number", required=True)
@click.option("--reason", required=True, help="Why this write-off is being undone.")
@click.option("--dry-run", is_flag=True, help="Undo the write-off and undo it, so the report is real.")
@click.pass_context
def declaration_restore(ctx: click.Context, number: str, reason: str, dry_run: bool) -> int:
    """Undo a write-off that should not have happened, and owe the debt again."""
    app = app_of(ctx)
    with app.write() as repos:
        declaration = require_declaration(repos, number)
        assessment = current_assessment(repos, declaration)
        service = WriteOffService(repos)
        restored = plan_or_apply(repos, dry_run, lambda: service.restore(assessment.id, reason=reason))
    return emit_payload(
        ctx,
        {
            "rows": [row.to_dict() for row in restored],
            "declaration": number,
        },
        title="write-off restored",
    )


__all__ = ["register_money_actions"]


def register_money_actions(group: click.Group) -> None:
    """Attach the money commands to the declarations group."""
    for command in (
        declaration_write_off,
        declaration_recover,
        declaration_restore,
    ):
        group.add_command(command)
