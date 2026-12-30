"""Recording a day's receipts from a bank export.

The money arrives as a file from the bank, one row per transfer, and recording it one command
at a time is how a receipt is missed and a declaration is chased for money already in hand. The
file names the trader, the amount, the method and the instant, plus an optional reference and
note.

Every row is checked before any of them is recorded, so a bad row leaves the ledger exactly as
it was. A row that would record the same amount, on the same day, with the same reference as a
payment already in the book is refused as a duplicate: re-importing the same export is a
mistake, and the file should say so rather than double the trader's credit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dutyloom.clock import day_of, parse_instant
from dutyloom.domain.context import Repos
from dutyloom.domain.payments import PaymentService
from dutyloom.domain.validation import require_code
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.ids import EntityPrefix, require_identifier
from dutyloom.io.csv_io import CsvRow, read_rows
from dutyloom.money import Money, require_positive
from dutyloom.spec.billing import Payment
from dutyloom.spec.enums import PaymentMethod

REQUIRED_COLUMNS = ("trader", "amount", "method", "received_at")
OPTIONAL_COLUMNS = ("reference", "notes")


@dataclass(frozen=True)
class PlannedPayment:
    """One row of the statement, read and checked, before anything is recorded."""

    trader: str
    trader_id: str
    amount: Money
    method: str
    received_at: datetime
    reference: str | None
    notes: str | None
    reversed_at: datetime | None = None
    reversal_reason: str | None = None
    allocated: Money | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "trader": self.trader,
            "amount": self.amount.format(symbol="$"),
            "method": self.method,
            "received_at": self.received_at.isoformat(),
            "reference": self.reference,
        }


@dataclass
class PaymentsImport:
    """What a batch recorded, or would record on a dry run."""

    dry_run: bool
    planned: list[PlannedPayment] = field(default_factory=list)
    recorded: list[Payment] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        if self.dry_run:
            return {
                "dry_run": True,
                "would_record": len(self.planned),
                "total": Money(sum(row.amount.cents for row in self.planned)).format(symbol="$"),
                "rows": [row.to_dict() for row in self.planned],
            }
        return {
            "dry_run": False,
            "recorded": len(self.recorded),
            "total": Money(sum(payment.amount.cents for payment in self.recorded)).format(symbol="$"),
            "rows": [payment.to_dict() for payment in self.recorded],
        }


def _row(repos: Repos, row: CsvRow) -> PlannedPayment:
    code = require_code(row.require("trader"), field="trader code")
    try:
        trader = repos.traders.require_by_code(code)
    except DutyloomError as exc:
        # The row that named the trader is the context a reader needs; the refusal is the
        # one every other door gives.
        raise DutyloomError(
            exc.code, f"row {row.number}: {exc.message}", details={"row": row.number, **exc.details}
        ) from exc
    try:
        method = PaymentMethod.parse(row.require("method"), field="payment method")
    except DutyloomError as exc:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: {exc.message}",
            details={"row": row.number, "method": row.require("method")},
        ) from exc
    received_at = parse_instant(row.require("received_at"))
    repos.session.require_occurred(received_at)
    amount = Money.parse(row.require("amount"))
    try:
        # The same rule the payment command asks, with the row that broke it added: a receipt of
        # nothing is refused by the money rule, not by a second copy of it in the import.
        require_positive(amount, what="payment")
    except DutyloomError as exc:
        raise DutyloomError(
            exc.code,
            f"row {row.number}: {exc.message}",
            details={"row": row.number, **exc.details},
        ) from exc
    reversal = row.optional("reversed_at")
    reversed_at = parse_instant(reversal) if reversal else None
    if reversed_at is not None:
        repos.session.require_occurred(reversed_at)
    allocated_text = row.optional("allocated")
    allocated = Money.parse(allocated_text) if allocated_text else None
    if allocated is not None and allocated > amount:
        raise DutyloomError(ErrorCode.IMPORT_ROW_INVALID, "allocation exceeds receipt amount")
    return PlannedPayment(
        trader=trader.code,
        trader_id=trader.id,
        amount=amount,
        method=method.value,
        received_at=received_at,
        reference=row.optional("reference"),
        notes=row.optional("notes"),
        reversed_at=reversed_at,
        reversal_reason=row.optional("reversal_reason"),
        allocated=allocated,
    )


def read_batch(repos: Repos, path: Path) -> list[PlannedPayment]:
    """Read and check every row, refusing the first that cannot be recorded."""
    rows = read_rows(
        path,
        required=REQUIRED_COLUMNS,
        optional=(*OPTIONAL_COLUMNS, "id", "allocated", "reversed_at", "reversal_reason"),
        aliases={"trader_code": "trader"},
    )
    planned: list[PlannedPayment] = []
    tz = repos.session.timezone
    # Two cash payments can be identical on paper. In a Dutyloom export the original
    # receipt IDs distinguish them. Bank rows still use the desk day and reference.
    exported = all("id" in row.values and "allocated" in row.values for row in rows)
    seen: set[str | tuple[str, int, str | None, object]] = set()
    for row in rows:
        entry = _row(repos, row)
        key = (
            require_identifier(row.require("id"), expected_prefix=EntityPrefix.PAYMENT)
            if exported
            else (entry.trader_id, entry.amount.cents, entry.reference, day_of(entry.received_at, tz))
        )
        if key in seen:
            raise DutyloomError(
                ErrorCode.IMPORT_ROW_INVALID,
                f"row {row.number}: that receipt appears twice in this file",
                details={"row": row.number, "reference": entry.reference},
            )
        seen.add(key)
        # The whole book answers, not the last page of it: a trader with more receipts than a
        # page could import the same export twice and double their credit.
        already = repos.billing.payment_on_day(
            entry.trader_id,
            amount=entry.amount,
            reference=entry.reference,
            day=day_of(entry.received_at, tz),
            tz=tz,
        )
        if already is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                f"row {row.number}: that receipt is already in the book",
                details={"row": row.number, "payment": already.id},
            )
        planned.append(entry)
    return planned


def import_payments(
    repos: Repos, path: Path, *, dry_run: bool = False, auto_allocate: bool = True
) -> PaymentsImport:
    """Record one payment per row, or say what the batch would record."""
    planned = read_batch(repos, path)
    if dry_run:
        return PaymentsImport(dry_run=True, planned=planned)
    service = PaymentService(repos)
    recorded: list[Payment] = []
    for entry in planned:
        result = service.record(
            trader_id=entry.trader_id,
            amount=entry.amount,
            method=PaymentMethod(entry.method),
            received_at=entry.received_at,
            reference=entry.reference,
            notes=entry.notes,
            auto_allocate=False,
        )
        if entry.reversed_at is not None:
            recorded.append(
                repos.billing.reverse_payment(
                    result.payment.id,
                    reason=entry.reversal_reason or "imported reversal",
                    at=entry.reversed_at,
                )
            )
        else:
            if auto_allocate and (entry.allocated is None or entry.allocated.cents):
                service.allocate_all(result, max_amount=entry.allocated, at_receipt=True)
            recorded.append(result.payment)
    repos.session.record("payment", "import", "import", {"file": path.name, "payments": len(recorded)})
    return PaymentsImport(dry_run=False, planned=planned, recorded=recorded)
