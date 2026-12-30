"""Refund claims: opening one, moving it through approval, paying it out.

Split out of the payments module once that file passed 250 lines. The group is the
same one: ``dutyloom payment refund-*``.
"""

from __future__ import annotations

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_trader
from dutyloom.domain.refunds import RefundService
from dutyloom.domain.validation import require_code
from dutyloom.money import Money
from dutyloom.spec.enums import RefundState
from dutyloom.spec.refunds import RefundClaim


def register_refunds(group: click.Group) -> None:
    """Attach the refund commands to the payments group."""
    for command in (
        payment_refund_open,
        payment_refund_submit,
        payment_refund_decide,
        payment_refund_pay,
        payment_refund_withdraw,
        payment_refund_reopen,
        payment_refund_amend,
        payment_refund_show,
        payment_refund_list,
    ):
        group.add_command(command)


@click.command("refund-open")
@click.option("--assessment", "assessment_id", required=True)
@click.option("--amount", required=True)
@click.option("--reason", required=True)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Run the claim and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_refund_open(
    ctx: click.Context, assessment_id: str, amount: str, reason: str, dry_run: bool
) -> int:
    """Claim back duty the ledger collected beyond the assessment."""
    app = app_of(ctx)
    with app.write() as repos:
        claim = plan_or_apply(
            repos,
            dry_run,
            lambda: RefundService(repos).open_claim(assessment_id, amount=Money.parse(amount), reason=reason),
        )
    payload = claim.to_dict()
    return emit_payload(ctx, {"rows": [payload], "claim": claim.id}, title="refund")


@click.command("refund-submit")
@click.option("--claim", "claim_id", required=True)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Send the claim and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_refund_submit(ctx: click.Context, claim_id: str, dry_run: bool) -> int:
    """Send a claim to the authority."""
    app = app_of(ctx)
    with app.write() as repos:
        claim = plan_or_apply(repos, dry_run, lambda: RefundService(repos).submit(claim_id))
    detail = claim.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "claim": claim.id}, title="refund")


@click.command("refund-decide")
@click.option("--claim", "claim_id", required=True)
@click.option("--approve", "approve", flag_value=True, default=True)
@click.option("--reject", "approve", flag_value=False)
@click.option("--note", default=None, help="Required when rejecting.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Record the decision and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_refund_decide(
    ctx: click.Context, claim_id: str, approve: bool, note: str | None, dry_run: bool
) -> int:
    """Record the authority's decision on a claim."""
    app = app_of(ctx)
    with app.write() as repos:
        service = RefundService(repos)

        def decide() -> RefundClaim:
            return (
                service.approve(claim_id, note=note) if approve else service.reject(claim_id, note=note or "")
            )

        claim = plan_or_apply(repos, dry_run, decide)
    detail = claim.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "claim": claim.id}, title="refund")


@click.command("refund-pay")
@click.option("--claim", "claim_id", required=True)
@click.option("--reference", required=True, help="The payment reference the money left under.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Record the payment and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_refund_pay(ctx: click.Context, claim_id: str, reference: str, dry_run: bool) -> int:
    """Record that the refund left the account."""
    app = app_of(ctx)
    with app.write() as repos:
        claim = plan_or_apply(repos, dry_run, lambda: RefundService(repos).pay(claim_id, reference=reference))
    detail = claim.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "claim": claim.id}, title="refund")


@click.command("refund-withdraw")
@click.option("--claim", "claim_id", required=True)
@click.option("--note", required=True, help="Why the claim is being taken back.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Take the claim back and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_refund_withdraw(ctx: click.Context, claim_id: str, note: str, dry_run: bool) -> int:
    """Take a claim back before the authority decides it."""
    app = app_of(ctx)
    with app.write() as repos:
        claim = plan_or_apply(repos, dry_run, lambda: RefundService(repos).withdraw(claim_id, note=note))
    detail = claim.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "claim": claim.id, "rows": [detail]}, title="refund")


@click.command("refund-amend")
@click.option("--claim", "claim_id", required=True)
@click.option("--amount", required=True, help="The corrected amount.")
@click.option("--note", required=True, help="Why the amount changed.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Correct the amount and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_refund_amend(ctx: click.Context, claim_id: str, amount: str, note: str, dry_run: bool) -> int:
    """Correct the amount on an open refund claim."""
    app = app_of(ctx)
    with app.write() as repos:
        claim = plan_or_apply(
            repos,
            dry_run,
            lambda: RefundService(repos).amend(claim_id, amount=Money.parse(amount), note=note),
        )
    detail = claim.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "claim": claim.id, "rows": [detail]}, title="refund amended")


@click.command("refund-reopen")
@click.option("--claim", "claim_id", required=True)
@click.option("--note", required=True, help="Why the claim comes back.")
@click.option("--dry-run", is_flag=True, help="Reopen the claim and undo it, so the report is real.")
@click.pass_context
def payment_refund_reopen(ctx: click.Context, claim_id: str, note: str, dry_run: bool) -> int:
    """Put a withdrawn claim back in the queue."""
    app = app_of(ctx)
    with app.write() as repos:
        service = RefundService(repos)
        claim = plan_or_apply(repos, dry_run, lambda: service.reopen(claim_id, note=note))
    detail = claim.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {**detail, "claim": claim.id, "rows": [detail]}, title="refund reopened")


@click.command("refund-show")
@click.option("--claim", "claim_id", required=True)
@click.pass_context
def payment_refund_show(ctx: click.Context, claim_id: str) -> int:
    """One claim, with the overpayment behind it and how much of it is still free."""
    app = app_of(ctx)
    with app.read() as repos:
        file = RefundService(repos).file_for(claim_id)
    detail = file.to_dict()
    return emit_payload(ctx, {**detail, "rows": [detail]}, title="refund")


@click.command("refund-list")
@click.option("--trader", "trader_code", default=None)
@click.option("--state", "state", type=click.Choice([state.value for state in RefundState]), default=None)
@click.option("--limit", type=int, default=100, show_default=True)
@click.pass_context
def payment_refund_list(ctx: click.Context, trader_code: str | None, state: str | None, limit: int) -> int:
    """Refund claims with their declarations and how long they have been open."""
    app = app_of(ctx)
    with app.read() as repos:
        trader_id = None
        if trader_code:
            trader_id = require_trader(repos, require_code(trader_code, field="trader code")).id
        rows = RefundService(repos).listing(
            trader_id=trader_id,
            state=RefundState.parse(state, field="refund state") if state else None,
            limit=limit,
        )
    return emit_payload(ctx, {"rows": rows, "claims": len(rows)}, title="refunds")
