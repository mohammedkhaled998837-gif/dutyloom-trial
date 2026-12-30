"""What was declared against what the packing list says arrived.

The desk declares from the invoice, and the goods are counted off the packing list; when the two
disagree, the disagreement is the thing that holds the consignment at the port. Comparing them
by hand means reading two lists side by side and hoping nobody blinks.

This reads the packing list as a CSV - a heading code and a quantity per row - and sets it
against the lines declared on the shipment, per heading. A heading declared and not counted, a
heading counted and not declared, and a quantity that does not match are three different phone
calls, so they are three different rows. Nothing is stored: the file is evidence the desk holds,
and the comparison is an answer about it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dutyloom.domain.context import Repos
from dutyloom.io.csv_io import read_rows
from dutyloom.quantity import Quantity
from dutyloom.store.declarations_repo import DeclarationFilter

REQUIRED_COLUMNS = ("heading", "quantity")
OPTIONAL_COLUMNS = ("description",)


@dataclass(frozen=True)
class ManifestRow:
    """One heading, what the declaration says and what the packing list counted."""

    heading: str
    description: str
    declared: Quantity
    counted: Quantity

    @property
    def difference(self) -> Quantity:
        if self.counted.milli >= self.declared.milli:
            return Quantity(self.counted.milli - self.declared.milli)
        return Quantity(self.declared.milli - self.counted.milli)

    @property
    def verdict(self) -> str:
        if self.declared.milli == 0:
            return "not declared"
        if self.counted.milli == 0:
            return "not on the manifest"
        if self.declared.milli == self.counted.milli:
            return "matches"
        return "quantity differs"

    def to_dict(self) -> dict[str, Any]:
        return {
            "heading": self.heading,
            "description": self.description,
            "declared": self.declared.format(),
            "counted": self.counted.format(),
            "difference": self.difference.format(),
            "verdict": self.verdict,
        }


@dataclass(frozen=True)
class ManifestCheck:
    """Every heading the declaration and the packing list have between them."""

    shipment: str
    file: str
    rows: tuple[ManifestRow, ...]

    @property
    def clean(self) -> bool:
        return all(row.verdict == "matches" for row in self.rows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "shipment": self.shipment,
            "file": self.file,
            "headings": len(self.rows),
            "mismatched": sum(1 for row in self.rows if row.verdict != "matches"),
            "clean": self.clean,
            "rows": [row.to_dict() for row in self.rows],
        }


def read_manifest(path: Path) -> dict[str, tuple[str, Quantity]]:
    """Read the packing list as heading code to description and quantity."""
    rows = read_rows(path, required=REQUIRED_COLUMNS, optional=OPTIONAL_COLUMNS)
    counted: dict[str, tuple[str, Quantity]] = {}
    for row in rows:
        code = row.require("heading").strip()
        quantity = Quantity.parse(row.require("quantity"))
        description = row.optional("description") or ""
        previous = counted.get(code)
        counted[code] = (
            description or (previous[0] if previous else ""),
            quantity if previous is None else previous[1] + quantity,
        )
    return counted


def build(repos: Repos, shipment_reference: str, path: Path) -> ManifestCheck:
    """Compare one shipment's declared lines with a packing list."""
    shipment = repos.shipments.require_by_reference(shipment_reference.strip())
    counted = read_manifest(path)
    declared: dict[str, tuple[str, Quantity]] = {}
    for declaration in repos.declarations.all(DeclarationFilter(shipment_id=shipment.id, limit=None)):
        for line in repos.declarations.lines(declaration.id):
            heading = repos.tariff.get(line.heading_id)
            previous = declared.get(heading.code)
            declared[heading.code] = (
                heading.description,
                line.quantity if previous is None else previous[1] + line.quantity,
            )
    rows: list[ManifestRow] = []
    for code in sorted(set(declared) | set(counted)):
        declared_quantity = declared.get(code, ("", Quantity.zero()))[1]
        counted_quantity = counted.get(code, ("", Quantity.zero()))[1]
        description = (
            declared.get(code, ("", Quantity.zero()))[0] or counted.get(code, ("", Quantity.zero()))[0]
        )
        rows.append(
            ManifestRow(
                heading=code,
                description=description,
                declared=declared_quantity,
                counted=counted_quantity,
            )
        )
    rows.sort(key=lambda row: (row.verdict == "matches", row.heading))
    return ManifestCheck(shipment=shipment.reference, file=path.name, rows=tuple(rows))
