"""Reading and writing CSV without surprises.

Every import names the columns it needs. A file that is missing one, has an extra
one, or repeats a header is refused with the row number and the column name,
because a silent column shift is how a tariff schedule gets corrupted. Quoting
follows RFC 4180 through the standard library; nothing here re-implements a
parser.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.paths import require_writable


@dataclass(frozen=True)
class CsvRow:
    """One data row with its line number for error messages."""

    number: int
    values: Mapping[str, str]

    def require(self, column: str) -> str:
        value = self.values.get(column, "").strip()
        if not value:
            raise DutyloomError(
                ErrorCode.IMPORT_ROW_INVALID,
                f"row {self.number}: column '{column}' is empty",
                details={"row": self.number, "column": column},
            )
        return value

    def optional(self, column: str) -> str | None:
        value = self.values.get(column, "").strip()
        return value or None


def read_rows(
    path: Path,
    *,
    required: Sequence[str],
    optional: Sequence[str] = (),
    aliases: Mapping[str, str] | None = None,
) -> list[CsvRow]:
    """Read a CSV file, validating its header against the columns the caller needs.

    ``aliases`` maps another door's column name onto the one this import reads, so a file written by
    the export of the same entity can be fed back in: the export names the shipment by its reference,
    and asking a broker to rename a column before importing their own file is a trap.
    """
    rename = dict(aliases or {})
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise DutyloomError(
            ErrorCode.FILE_UNREADABLE,
            "could not read the file",
            details={"path": str(path), "error": str(exc)},
        ) from exc
    if not text.strip():
        raise DutyloomError(ErrorCode.IMPORT_ABORTED, "the file is empty", details={"path": str(path)})
    reader = csv.DictReader(io.StringIO(text))
    raw_header = list(reader.fieldnames or [])
    header = [rename.get(column, column) for column in (reader.fieldnames or [])]
    missing = [column for column in required if column not in header]
    if missing:
        raise DutyloomError(
            ErrorCode.IMPORT_ABORTED,
            "the file is missing required columns",
            details={"missing": missing, "header": raw_header or header},
        )
    unknown = [column for column in header if column not in set(required) | set(optional)]
    if unknown:
        # The refusal names the columns this import does take: "unknown column: rate" leaves the
        # broker guessing between ad_valorem_rate, specific_rate and duty_rate, and guessing at a
        # tariff schedule is how a rate ends up on the wrong heading.
        raise DutyloomError(
            ErrorCode.IMPORT_ABORTED,
            "the file has columns this import does not understand: "
            f"{', '.join(unknown)}; it reads {', '.join(required)}"
            + (f", and optionally {', '.join(optional)}" if optional else ""),
            details={
                "unknown": unknown,
                "accepted": list(required),
                "optional": list(optional),
                "header": raw_header or header,
            },
        )
    rows: list[CsvRow] = []
    for index, raw in enumerate(reader, start=2):
        if None in raw:
            raise DutyloomError(
                ErrorCode.IMPORT_ROW_INVALID,
                f"row {index} has more fields than the header",
                details={"row": index},
            )
        values = {rename.get(key, key): (value or "") for key, value in raw.items() if key is not None}
        if not any(value.strip() for value in values.values()):
            continue
        rows.append(CsvRow(number=index, values=values))
    if not rows:
        raise DutyloomError(ErrorCode.IMPORT_ABORTED, "the file has a header but no data rows")
    return rows


def write_rows(
    path: Path,
    *,
    columns: Sequence[str],
    rows: Iterable[Mapping[str, object]],
    force: bool = False,
) -> int:
    """Write rows to a CSV file, returning how many were written.

    Refuses a path that already holds a file unless ``force`` says to replace it: an export is
    the only copy of what it wrote, and the file it would land on is somebody's work.
    """
    require_writable(path, force=force)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="raise")
            writer.writeheader()
            written = 0
            for row in rows:
                writer.writerow({column: row.get(column, "") for column in columns})
                written += 1
    except OSError as exc:
        raise DutyloomError(
            ErrorCode.FILE_WRITE_FAILED,
            "could not write the file",
            details={"path": str(path), "error": str(exc)},
        ) from exc
    return written


def iter_chunks(rows: Sequence[CsvRow], size: int) -> Iterator[Sequence[CsvRow]]:
    """Chunk rows so a large import reports progress without loading twice."""
    if size < 1:
        raise DutyloomError(ErrorCode.INVALID_INPUT, "chunk size must be positive")
    for start in range(0, len(rows), size):
        yield rows[start : start + size]
