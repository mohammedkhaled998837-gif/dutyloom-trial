"""Reading a bank statement CSV into statement lines.

Every bank exports a different header, so the file is read against the three
columns that actually carry meaning - the value date, the amount and the
reference - and anything else is ignored. A row that cannot be read fails the
whole file with the row number, because reconciling half a statement produces a
report that is wrong in a way nobody notices.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Final

from dutyloom.domain.reconciliation import StatementLine
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.csv_io import CsvRow, read_rows
from dutyloom.money import Money

REQUIRED_COLUMNS: Final = ("value_date", "amount")
OPTIONAL_COLUMNS: Final = ("reference", "description")
MAX_ROWS: Final = 20_000


def _value_date(row: CsvRow) -> date:
    text = row.require("value_date")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: value_date is not an ISO date",
            details={"row": row.number, "value_date": text},
        ) from exc


def _amount(row: CsvRow) -> Money:
    text = row.require("amount")
    try:
        amount = Money.parse(text, allow_negative=True)
    except DutyloomError as exc:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: amount is not a money value",
            details={"row": row.number, "amount": text},
        ) from exc
    if amount.cents == 0:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: statement amounts must be nonzero",
            details={"row": row.number, "amount": text},
        )
    return amount


def read_statement(path: Path) -> list[StatementLine]:
    """Read a statement CSV into lines, in file order."""
    rows = read_rows(path, required=REQUIRED_COLUMNS, optional=OPTIONAL_COLUMNS)
    if len(rows) > MAX_ROWS:
        raise DutyloomError(
            ErrorCode.IMPORT_ABORTED,
            f"the statement has more than {MAX_ROWS} rows; split it by month",
            details={"rows": len(rows), "limit": MAX_ROWS},
        )
    lines: list[StatementLine] = []
    for row in rows:
        lines.append(
            StatementLine(
                number=row.number,
                value_date=_value_date(row),
                amount=_amount(row),
                reference=row.optional("reference"),
                description=row.optional("description"),
            )
        )
    if not lines:
        raise DutyloomError(
            ErrorCode.IMPORT_ABORTED, "the statement has no data rows", details={"path": str(path)}
        )
    return lines


__all__ = ["MAX_ROWS", "OPTIONAL_COLUMNS", "REQUIRED_COLUMNS", "read_statement"]
