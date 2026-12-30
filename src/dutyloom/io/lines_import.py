"""Importing declaration lines from CSV.

A real declaration can carry fifty lines; typing them one command at a time is
how mistakes happen. The file names a heading code, a description, a quantity, a
unit price and an origin, plus the optional program, certificate and licence
references. The import is all-or-nothing inside the caller's transaction: a bad
row leaves the declaration exactly as it was.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from dutyloom.domain.context import Repos
from dutyloom.domain.declarations import DeclarationService
from dutyloom.domain.validation import require_code, require_country, require_description
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.csv_io import CsvRow, read_rows
from dutyloom.money import Money
from dutyloom.quantity import Quantity
from dutyloom.spec.declarations import Declaration, DeclarationLine

REQUIRED_COLUMNS = ("heading", "description", "quantity", "unit_price", "origin")
OPTIONAL_COLUMNS = (
    "program",
    "certificate",
    "licence",
    "declaration",
    "line_no",
    "customs_value_usd",
    "duty",
    "tax",
    "rule",
    "rate",
    "note",
)


@dataclass
class LinesImport:
    """What a line import created."""

    declaration: Declaration
    lines: list[DeclarationLine] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "declaration": self.declaration.number,
            "imported": len(self.lines),
            "rows": [line.to_dict() for line in self.lines],
        }


def _program_id(repos: Repos, row: CsvRow) -> str | None:
    code = row.optional("program")
    if code is None:
        return None
    program = repos.programs.require_by_code(require_code(code, field="program code"))
    return program.id


def parse_line(repos: Repos, row: CsvRow) -> dict[str, object]:
    """Turn one CSV row into the values the service expects."""
    heading_code = require_code(row.require("heading"), field="heading code")
    heading = repos.tariff.require_by_code(heading_code)
    return {
        "heading_id": heading.id,
        "description": require_description(row.require("description")),
        "quantity": Quantity.parse(row.require("quantity")),
        "unit_price": Money.parse(row.require("unit_price")),
        "origin_country": require_country(row.require("origin"), field="origin country"),
        "preference_program_id": _program_id(repos, row),
        "certificate_ref": row.optional("certificate"),
        "licence_ref": row.optional("licence"),
    }


def import_lines(repos: Repos, declaration_id: str, path: Path) -> LinesImport:
    """Add every row in the file to a draft declaration."""
    rows = read_rows(path, required=REQUIRED_COLUMNS, optional=OPTIONAL_COLUMNS)
    service = DeclarationService(repos)
    declaration = repos.declarations.get(declaration_id)
    # A whole-book export may span many declarations. Never combine their goods.
    numbers = {row.optional("declaration") for row in rows}
    if len(numbers) > 1:
        rows = [row for row in rows if row.optional("declaration") == declaration.number]
        if not rows:
            raise DutyloomError(ErrorCode.IMPORT_ROW_INVALID, "no exported lines match this declaration")
    imported: list[DeclarationLine] = []
    for row in rows:
        try:
            values = parse_line(repos, row)
            service.add_line(
                declaration.id,
                heading_id=str(values["heading_id"]),
                description=str(values["description"]),
                quantity=values["quantity"],  # type: ignore[arg-type]
                unit_price=values["unit_price"],  # type: ignore[arg-type]
                origin_country=str(values["origin_country"]),
                preference_program_id=values["preference_program_id"],  # type: ignore[arg-type]
                certificate_ref=values["certificate_ref"],  # type: ignore[arg-type]
                licence_ref=values["licence_ref"],  # type: ignore[arg-type]
            )
        except DutyloomError as exc:
            raise DutyloomError(
                exc.code,
                f"row {row.number}: {exc.message}",
                exit_code=exc.exit_code,
                details={**exc.details, "row": row.number},
            ) from exc
        imported = repos.declarations.lines(declaration.id)
    repos.session.record("declaration", declaration.id, "import", {"file": path.name, "lines": len(rows)})
    return LinesImport(declaration=repos.declarations.get(declaration.id), lines=imported)
