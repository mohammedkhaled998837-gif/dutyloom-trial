"""A plan is the write rolled back, so it must leave the database exactly as it found it.

``plan_or_apply`` runs the command's own call inside a savepoint, which is why a dry run cannot
refuse what the write accepts. The other half of that promise is the rollback: if a savepoint ever
stopped unwinding, the plan would quietly become a write and the preview would be a receipt.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import CliResult

CREATION_DOORS = (
    ("trader", "add", "--code", "NEWCO", "--name", "New Co"),
    (
        "tariff",
        "add",
        "--code",
        "9999.99",
        "--description",
        "Placeholder",
        "--unit",
        "pcs",
        "--basis",
        "ad_valorem",
        "--ad-valorem",
        "5%",
    ),
    (
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH-2",
        "--reference",
        "LIC-77",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
    ),
    (
        "shipment",
        "add",
        "--reference",
        "SHP-7",
        "--trader",
        "ACME",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-03-01T09:00:00Z",
    ),
    (
        "bond",
        "add",
        "--trader",
        "ACME",
        "--reference",
        "BND-7",
        "--kind",
        "surety",
        "--limit",
        "1000",
        "--valid-until",
        "2026-12-31T00:00:00Z",
    ),
    (
        "declaration",
        "create",
        "--number",
        "DECL-9",
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        "100",
        "--insurance",
        "20",
    ),
    ("config", "set-write-off-limit", "50"),
)


@pytest.mark.parametrize(("argv"), CREATION_DOORS, ids=lambda argv: " ".join(argv[:2]))
def test_a_creation_plan_leaves_no_row_behind(
    seeded: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli(*argv, "--dry-run")
    assert result.code == 0, result.text
    assert result.payload is not None
    assert db_fingerprint(database) == before, f"{' '.join(argv)} wrote while it planned"


MONEY_DOORS = (
    (
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        "10.00",
        "--received-at",
        "2026-03-02T10:00:00Z",
        "--method",
        "transfer",
    ),
    ("declaration", "write-off", "--declaration", "DECL-1", "--amount", "5.00", "--reason", "x"),
    ("dispute", "open", "--declaration", "DECL-1", "--reason", "misclassified"),
    (
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        "10.00",
        "--received-at",
        "2026-03-02T10:00:00Z",
        "--method",
        "transfer",
        "--no-allocate",
    ),
)


@pytest.mark.parametrize(("argv"), MONEY_DOORS, ids=lambda argv: " ".join(argv[:2]))
def test_a_money_plan_leaves_no_row_behind(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
    argv: tuple[str, ...],
) -> None:
    before = db_fingerprint(database)
    result = cli(*argv, "--dry-run")
    assert result.code in (0, 1), result.text
    assert db_fingerprint(database) == before, f"{' '.join(argv)} wrote while it planned"


def test_a_refused_door_plans_nothing_either(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    """The refusals that stop a write must stop a plan too, and leave no trace of trying."""
    before = db_fingerprint(database)
    refused = cli(
        "payment",
        "refund-open",
        "--assessment",
        lodged["assessment_id"],
        "--amount",
        "5.00",
        "--reason",
        "overpaid",
        "--dry-run",
    )
    assert refused.code == 2, refused.text
    assert db_fingerprint(database) == before


def test_the_plan_and_the_write_report_the_same_thing(
    lodged: dict[str, str],
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    """What the preview promised is what the write does: same payload, one row apart."""
    argv = (
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        "10.00",
        "--received-at",
        "2026-03-02T10:00:00Z",
        "--method",
        "transfer",
    )
    before = db_fingerprint(database)
    planned = cli(*argv, "--dry-run")
    assert planned.code == 0, planned.text
    assert db_fingerprint(database) == before
    written = cli(*argv)
    assert written.code == 0, written.text
    assert planned.payload is not None
    assert written.payload is not None
    # The plan carries one extra key: it says it is a plan.
    assert set(planned.payload) - {"dry_run"} == set(written.payload)
    assert planned.payload["payment"]["amount"] == written.payload["payment"]["amount"]
    assert planned.payload["payment"]["id"] != written.payload["payment"]["id"]
