"""Documents are what a lodgement is checked against, so copying them is previewed too.

Copying a declaration's documents from another one writes a row per document, and the two config
setters decide which documents are required at all. Each is fingerprinted around its preview.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult
from tests.factories import Factories


def test_copying_documents_plans_without_writing(
    lodged: dict[str, str],
    make: Factories,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    make.lodged("DECL-2")
    before = db_fingerprint(database)
    result = cli(
        "declaration",
        "copy-documents",
        "--declaration",
        "DECL-1",
        "--from",
        "DECL-2",
        "--dry-run",
    )
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before


@pytest.mark.parametrize(
    "argv",
    [
        ("set-required-documents", "--kind", "invoice"),
        ("set-heading-documents", "--heading", "8471.30", "--kind", "certificate"),
    ],
    ids=lambda argv: argv[0],
)
def test_a_document_setting_plans_without_writing(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli("config", *argv, "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before, f"config {argv[0]} wrote while it planned"
