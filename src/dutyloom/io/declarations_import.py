"""Importing a batch of declarations from CSV.

A broker's clerk types a batch of declarations from a spreadsheet, one row per declaration: a
number, the shipment it belongs to, the currency, and the costs to apportion. Doing that one
command at a time is how the ninth row gets the eighth row's shipment.

The import checks every row before it writes any of them, and it runs inside the caller's
transaction, so a bad row leaves the book exactly as it was. A dry run answers the same
questions without writing, which is what a clerk wants before committing a batch they typed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_currency, require_reference
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.csv_io import CsvRow, read_rows
from dutyloom.money import Money
from dutyloom.spec.declarations import Declaration

REQUIRED_COLUMNS = ("number", "shipment", "currency")
OPTIONAL_COLUMNS = ("freight", "insurance", "other_costs", "notes")

# The export names the shipment by its reference; a file written by `data export-declarations` can be
# read back in without renaming a column first.
COLUMN_ALIASES = {"shipment_reference": "shipment"}

# The export also writes the figures it computed and the state the declaration had reached. The import
# recomputes the figures and never lets a file set a state - a declaration arrives as a draft - so
# these columns are accepted and ignored rather than refused.
IGNORED_COLUMNS = (
    "state",
    "trader_code",
    "fx_rate",
    "lodged_at",
    "released_at",
    "customs_value_usd",
    "duty",
    "tax",
    "fees",
    "total",
    "version",
)


@dataclass(frozen=True)
class PlannedDeclaration:
    """One row of the file, read and checked, before anything is written."""

    number: str
    shipment: str
    shipment_id: str
    currency: str
    freight: Money
    insurance: Money
    other_costs: Money
    notes: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "number": self.number,
            "shipment": self.shipment,
            "currency": self.currency,
            "freight": self.freight.invoice(self.currency),
            "insurance": self.insurance.invoice(self.currency),
            "other_costs": self.other_costs.invoice(self.currency),
        }


@dataclass
class DeclarationsImport:
    """What a batch import created, or would create on a dry run."""

    dry_run: bool
    planned: list[PlannedDeclaration] = field(default_factory=list)
    declarations: list[Declaration] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        if self.dry_run:
            return {
                "dry_run": True,
                "would_create": len(self.declarations),
                "rows": [row.to_dict() for row in self.planned],
            }
        return {
            "dry_run": False,
            "created": len(self.declarations),
            "rows": [
                {
                    "number": declaration.number,
                    "shipment": declaration.shipment_id,
                    "currency": declaration.currency,
                    "state": declaration.state.value,
                }
                for declaration in self.declarations
            ],
        }


def _money(row: CsvRow, column: str) -> Money:
    value = row.optional(column)
    if value is None:
        return Money.zero()
    try:
        return Money.parse(value)
    except DutyloomError as exc:
        raise DutyloomError(
            exc.code,
            f"row {row.number}: {exc.message}",
            exit_code=exc.exit_code,
            details={**exc.details, "row": row.number, "column": column},
        ) from exc


def read_batch(repos: Repos, path: Path) -> list[PlannedDeclaration]:
    """Read and check every row of the file without writing anything.

    A number that appears twice in the file, or once already in the book, is a clerk's typing
    mistake and is refused by the row that carries it, before any declaration is created.
    """
    rows = read_rows(
        path,
        required=REQUIRED_COLUMNS,
        optional=OPTIONAL_COLUMNS + IGNORED_COLUMNS,
        aliases=COLUMN_ALIASES,
    )
    planned: list[PlannedDeclaration] = []
    seen: set[str] = set()
    for row in rows:
        number = require_reference(row.require("number"), field="declaration number")
        if number in seen:
            raise DutyloomError(
                ErrorCode.IMPORT_ROW_INVALID,
                f"row {row.number}: the number {number} appears twice in this file",
                details={"row": row.number, "number": number},
            )
        seen.add(number)
        if repos.declarations.find_by_number(number) is not None:
            raise DutyloomError(
                ErrorCode.CONFLICT,
                f"row {row.number}: a declaration with that number already exists",
                details={"row": row.number, "number": number},
            )
        reference = require_reference(row.require("shipment"), field="shipment reference")
        try:
            shipment = repos.shipments.require_by_reference(reference)
        except DutyloomError as exc:
            # The row that named the shipment is the context the reader needs; the refusal
            # itself is the one every other door gives.
            raise DutyloomError(
                exc.code, f"row {row.number}: {exc.message}", details={"row": row.number, **exc.details}
            ) from exc
        planned.append(
            PlannedDeclaration(
                number=number,
                shipment=shipment.reference,
                shipment_id=shipment.id,
                currency=require_currency(row.require("currency")),
                freight=_money(row, "freight"),
                insurance=_money(row, "insurance"),
                other_costs=_money(row, "other_costs"),
                notes=row.optional("notes"),
            )
        )
    return planned


def import_declarations(repos: Repos, path: Path, *, dry_run: bool = False) -> DeclarationsImport:
    """Create one draft declaration per row, or say what the batch would create.

    The dry run creates the declarations and rolls the savepoint back, because the rules that
    decide whether a row can become a declaration - the trader may not be on hold, the currency
    needs a rate on the day - live in the service that writes it, and a plan that did not run that
    service would promise rows the run then refuses.
    """
    planned = read_batch(repos, path)
    if dry_run:
        with repos.session.savepoint():
            created = _create(repos, planned)
        return DeclarationsImport(dry_run=True, planned=planned, declarations=created)
    created = _create(repos, planned)
    repos.session.record(
        "declaration",
        "import",
        "import",
        {"file": path.name, "declarations": len(created)},
    )
    return DeclarationsImport(dry_run=False, planned=planned, declarations=created)


def _create(repos: Repos, planned: list[PlannedDeclaration]) -> list[Declaration]:
    """Create one draft declaration per planned row, refusing the first the service refuses."""
    service = DeclarationService(repos)
    return [
        service.create(
            number=row.number,
            shipment_id=row.shipment_id,
            currency=row.currency,
            freight=row.freight,
            insurance=row.insurance,
            other_costs=row.other_costs,
            notes=row.notes,
        )
        for row in planned
    ]
