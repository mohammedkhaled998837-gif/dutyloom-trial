"""Importing a tariff schedule from CSV.

A schedule arrives as a file with a code, a description, a unit, a duty basis and
the numbers that basis needs. The import is all-or-nothing: one bad row aborts
the file inside the transaction, so a schedule is never half loaded. Rows are
created, never updated - changing a duty rate is a deliberate act, not a side
effect of re-importing a file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from dutyloom.domain.context import Repos
from dutyloom.domain.validation import require_code, require_description
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.csv_io import CsvRow, read_rows
from dutyloom.money import Money
from dutyloom.rates import Rate
from dutyloom.spec.enums import DutyBasis
from dutyloom.spec.tariff import Heading, HeadingDraft

COLUMNS = ("code", "description", "unit", "basis")
OPTIONAL_COLUMNS = (
    "ad_valorem_rate",
    "specific_rate",
    "min_duty",
    "max_duty",
    "restricted",
    "licence_authority",
    "de_minimis",
)


@dataclass
class ImportOutcome:
    """What an import created, and what it refused."""

    created: list[Heading] = field(default_factory=list)
    skipped: list[tuple[int, str]] = field(default_factory=list)
    planned: list[Heading] = field(default_factory=list)
    dry_run: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "created": len(self.created),
            "skipped": [{"row": row, "reason": reason} for row, reason in self.skipped],
            "codes": [heading.code for heading in self.created],
            "planned": [draft.code for draft in self.planned],
            "dry_run": self.dry_run,
        }


def parse_heading(row: CsvRow) -> HeadingDraft:
    """Turn one CSV row into a validated heading draft."""
    basis = DutyBasis.parse(row.require("basis"), field="duty basis")
    ad_valorem = Rate.parse(row.optional("ad_valorem_rate") or "0")
    specific = Money.parse(row.optional("specific_rate") or "0")
    min_duty_raw = row.optional("min_duty")
    max_duty_raw = row.optional("max_duty")
    de_minimis_raw = row.optional("de_minimis")
    restricted_raw = (row.optional("restricted") or "false").strip().lower()
    if restricted_raw not in {"true", "false", "yes", "no", "1", "0"}:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: restricted must be true or false",
            details={"row": row.number, "value": restricted_raw},
        )
    restricted = restricted_raw in {"true", "yes", "1"}
    if basis in {DutyBasis.AD_VALOREM} and ad_valorem.basis_points == 0:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: an ad valorem heading needs an ad valorem rate",
            details={"row": row.number},
        )
    if basis is DutyBasis.SPECIFIC and specific.cents == 0:
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: a specific heading needs a specific rate",
            details={"row": row.number},
        )
    if restricted and not row.optional("licence_authority"):
        raise DutyloomError(
            ErrorCode.IMPORT_ROW_INVALID,
            f"row {row.number}: a restricted heading needs a licence authority",
            details={"row": row.number},
        )
    return HeadingDraft(
        code=require_code(row.require("code"), field="heading code"),
        description=require_description(row.require("description")),
        unit=require_code(row.require("unit"), field="unit"),
        basis=basis,
        ad_valorem_rate=ad_valorem,
        specific_rate=specific,
        min_duty=Money.parse(min_duty_raw) if min_duty_raw else None,
        max_duty=Money.parse(max_duty_raw) if max_duty_raw else None,
        restricted=restricted,
        licence_authority=row.optional("licence_authority"),
        de_minimis=Money.parse(de_minimis_raw) if de_minimis_raw else None,
    )


def import_schedule(repos: Repos, path: Path, *, dry_run: bool = False) -> ImportOutcome:
    """Load a whole schedule in one transaction, or say what loading it would do.

    A dry run parses and validates every row exactly as the real import does, then
    stops before the first write. That is what a broker wants before loading a
    schedule downloaded from an authority: the same answer about which rows would
    land and which are already present, with nothing changed.
    """
    rows = read_rows(path, required=COLUMNS, optional=OPTIONAL_COLUMNS)
    outcome = ImportOutcome(dry_run=dry_run)
    drafts: list[HeadingDraft] = []
    for row in rows:
        draft = parse_heading(row)
        if repos.tariff.find_by_code(draft.code) is not None:
            outcome.skipped.append((row.number, f"heading {draft.code} already exists"))
            continue
        drafts.append(draft)
    if dry_run:
        # The plan is the import, undone: every draft goes through the same create the run calls,
        # so a row the schedule refuses is refused here too, and the savepoint takes the rows back.
        with repos.session.savepoint():
            outcome.planned = [repos.tariff.create(draft) for draft in drafts]
        return outcome
    for draft in drafts:
        outcome.created.append(repos.tariff.create(draft))
    repos.session.record(
        "heading",
        "schedule",
        "import",
        {"created": len(outcome.created), "skipped": len(outcome.skipped), "file": path.name},
    )
    return outcome
