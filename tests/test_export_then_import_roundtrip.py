"""What an export writes, an import reads: the two doors agree on the file between them.

An export is the only thing a desk hands to another system, and the import is the only way it comes
back. The export names the shipment by its reference and writes the figures it computed; the import
used to refuse both, so the file it produced could not be read back in.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from dutyloom.clock import FixedClock
from tests.conftest import CliResult


def test_the_declarations_export_can_be_imported(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    target = tmp_path / "declarations.csv"
    exported = cli("data", "export-declarations", str(target))
    assert exported.code == 0, exported.text
    text = target.read_text(encoding="utf-8")
    # The declaration already in the book keeps its number; the copy gets a new one.
    second = tmp_path / "declarations-copy.csv"
    second.write_text(text.replace("DECL-1", "DECL-9"), encoding="utf-8")
    checked = cli("data", "import-declarations", str(second), "--dry-run")
    assert checked.code == 0, checked.text
    assert checked.payload is not None
    assert checked.payload["would_create"] == 1


def test_the_export_header_is_the_one_the_import_reads(
    pinned: FixedClock,
    seeded: dict[str, str],
    lodged: dict[str, str],
    tmp_path: Path,
    cli: Callable[..., CliResult],
) -> None:
    target = tmp_path / "declarations.csv"
    cli("data", "export-declarations", str(target))
    header = target.read_text(encoding="utf-8").splitlines()[0].split(",")
    assert "shipment_reference" in header
    # The import reads the reference as the shipment and recomputes the rest, so the same file is
    # refused only for the reason it should be: the number is already in the book.
    refused = cli("data", "import-declarations", str(target), "--dry-run")
    assert refused.code == 2
