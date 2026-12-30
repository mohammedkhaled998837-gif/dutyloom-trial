"""``dutyloom payment`` commands."""

from __future__ import annotations

from pathlib import Path

import click

from dutyloom.cli.common import app_of, emit_payload, plan_or_apply, require_trader
from dutyloom.clock import parse_instant
from dutyloom.domain.payments import PaymentService
from dutyloom.domain.reconciliation import DEFAULT_TOLERANCE_DAYS, Reconciler
from dutyloom.domain.validation import require_code, require_notes, require_reference
from dutyloom.errors import ExitCode
from dutyloom.io.statement_import import read_statement
from dutyloom.money import Money
from dutyloom.spec.enums import PaymentMethod


@click.group(name="payment")
def payments_group() -> None:
    """Record money and settle assessments."""


@payments_group.command("record")
@click.option("--trader", "trader_code", required=True)
@click.option("--amount", required=True, help="Amount received.")
@click.option(
    "--method",
    type=click.Choice([method.value for method in PaymentMethod]),
    required=True,
)
@click.option("--received-at", required=True, help="ISO-8601 instant with an offset.")
@click.option("--reference", default=None, help="Bank or cheque reference.")
@click.option("--notes", default=None)
@click.option("--no-allocate", is_flag=True, help="Record the money without settling anything.")
@click.option("--dry-run", is_flag=True, help="Record the money and undo it, so the report is real.")
@click.pass_context
def payment_record(
    ctx: click.Context,
    trader_code: str,
    amount: str,
    method: str,
    received_at: str,
    reference: str | None,
    notes: str | None,
    no_allocate: bool,
    dry_run: bool,
) -> int:
    """Record a payment and apply it to the trader's oldest outstanding duty."""
    app = app_of(ctx)
    with app.write() as repos:
        trader = require_trader(repos, require_code(trader_code, field="trader code"))
        service = PaymentService(repos)
        result = plan_or_apply(
            repos,
            dry_run,
            lambda: service.record(
                trader_id=trader.id,
                amount=Money.parse(amount),
                method=PaymentMethod.parse(method, field="payment method"),
                received_at=parse_instant(received_at),
                reference=require_notes(reference),
                notes=require_notes(notes),
                auto_allocate=not no_allocate,
            ),
        )
    payload = result.to_dict()
    payload["rows"] = [allocation.to_dict() for allocation in result.allocations]
    return emit_payload(ctx, payload, title="payment")


@payments_group.command("list")
@click.option("--trader", "trader_code", required=True)
@click.option("--limit", type=int, default=50, show_default=True)
@click.pass_context
def payment_list(ctx: click.Context, trader_code: str, limit: int) -> int:
    """List a trader's payments, newest first."""
    app = app_of(ctx)
    with app.read() as repos:
        trader = require_trader(repos, require_code(trader_code, field="trader code"))
        payments = repos.billing.payments(trader.id, limit=limit)
        rows = []
        for payment in payments:
            payload = payment.to_dict()
            payload["unallocated"] = repos.billing.unallocated(payment.id).format(symbol="$")
            rows.append(payload)
    return emit_payload(ctx, {"rows": rows, "trader": trader.code}, title="payments")


@payments_group.command("show")
@click.option("--payment", "payment_id", required=True)
@click.pass_context
def payment_show(ctx: click.Context, payment_id: str) -> int:
    """Show one payment and everything it was applied to."""
    app = app_of(ctx)
    with app.read() as repos:
        payment = repos.billing.get_payment(payment_id)
        payload = payment.to_dict()
        payload["unallocated"] = repos.billing.unallocated(payment.id).format(symbol="$")
        payload["allocations"] = [
            allocation.to_dict() for allocation in repos.billing.allocations_for_payment(payment.id)
        ]
    return emit_payload(ctx, {"rows": [payload], "payment": payment.id}, title="payment")


@payments_group.command("reconcile")
@click.option("--trader", "trader_code", required=True)
@click.option(
    "--file",
    "statement_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=str),
    help="Bank statement CSV with value_date, amount and reference columns.",
)
@click.option(
    "--tolerance-days",
    type=int,
    default=DEFAULT_TOLERANCE_DAYS,
    show_default=True,
    help="How many days a payment may sit either side of the statement date.",
)
@click.pass_context
def payment_reconcile(ctx: click.Context, trader_code: str, statement_path: str, tolerance_days: int) -> int:
    """Pair positive receipts and negative returns on their own dates for one trader."""
    app = app_of(ctx)
    lines = read_statement(Path(statement_path))
    with app.read() as repos:
        result = Reconciler(repos).reconcile(lines, trader_code=trader_code, tolerance_days=tolerance_days)
    status = emit_payload(ctx, result.to_dict(), title="reconciliation")
    if result.balanced:
        return status
    return int(ExitCode.PARTIAL)


__all__ = ["payments_group", "require_reference"]


@payments_group.command("reverse")
@click.option("--payment", "payment_id", required=True)
@click.option("--reason", required=True, help="Why the money came back, for the audit trail.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Run the reversal and undo it, so the report describes the real effect.",
)
@click.pass_context
def payment_reverse(ctx: click.Context, payment_id: str, reason: str, dry_run: bool) -> int:
    """Undo a payment the bank returned, putting the declarations back to owing."""
    app = app_of(ctx)
    with app.write() as repos:
        service = PaymentService(repos)
        payment = plan_or_apply(repos, dry_run, lambda: service.reverse(payment_id, reason=reason))
    detail = payment.to_dict()
    detail["dry_run"] = dry_run
    return emit_payload(ctx, {"rows": [detail], "payment": payment.id}, title="payment")


from dutyloom.cli.commands.payment_refunds import register_refunds  # noqa: E402

register_refunds(payments_group)

import dutyloom.cli.commands.payment_credit_refund  # noqa: E402,F401
from dutyloom.cli.commands.payment_plan_instalments import register_plan_instalments  # noqa: E402
from dutyloom.cli.commands.payment_plan_payoff import register_plan_payoff  # noqa: E402
from dutyloom.cli.commands.payment_plan_restructure import register_plan_restructure  # noqa: E402
from dutyloom.cli.commands.payment_plans import register_plans  # noqa: E402

register_plans(payments_group)
register_plan_instalments(payments_group)
register_plan_restructure(payments_group)
register_plan_payoff(payments_group)


@payments_group.command("unapply")
@click.option("--payment", "payment_id", required=True)
@click.option("--assessment", "assessment_id", required=True)
@click.option("--amount", required=True, help="How much of the allocation comes back.")
@click.option("--dry-run", is_flag=True, help="Release the money and undo it, so the report is real.")
@click.pass_context
def payment_unapply(
    ctx: click.Context, payment_id: str, assessment_id: str, amount: str, dry_run: bool
) -> int:
    """Take money off a charge it was wrongly applied to."""
    app = app_of(ctx)
    with app.write() as repos:
        service = PaymentService(repos)
        left = plan_or_apply(
            repos,
            dry_run,
            lambda: service.release_allocation(payment_id, assessment_id, Money.parse(amount)),
        )
    row = {"assessment": assessment_id, "left": left.format(symbol="$")}
    return emit_payload(ctx, {"rows": [row]}, title="allocation released")


from dutyloom.cli.commands.payment_receipt import register_payment_receipts  # noqa: E402

register_payment_receipts(payments_group)

from dutyloom.cli.commands.payment_sweep import register_payment_sweep  # noqa: E402

register_payment_sweep(payments_group)

from dutyloom.cli.commands.payment_allocate import register_payment_allocate  # noqa: E402

register_payment_allocate(payments_group)

from dutyloom.cli.commands.payment_apply import register_payment_apply  # noqa: E402

register_payment_apply(payments_group)

from dutyloom.cli.commands.payment_unallocate import register_payment_unallocate  # noqa: E402

register_payment_unallocate(payments_group)

from dutyloom.cli.commands.payment_find import register_payment_find  # noqa: E402

register_payment_find(payments_group)
