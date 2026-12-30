"""A plan says it is a plan, so nothing downstream mistakes a preview for a receipt.

Every payload a `--dry-run` returns carries `dry_run: true` in the row and at the top. A script that
pipes the output can then refuse to post it as a real movement.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult


def _marked(payload: object) -> bool:
    if not isinstance(payload, dict):
        return False
    return payload.get("dry_run") is True


def test_a_payment_plan_is_marked(lodged: dict[str, str], cli: Callable[..., CliResult]) -> None:
    result = cli(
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
        "--dry-run",
    )
    assert result.code == 0, result.text
    assert _marked(result.payload)


def test_a_declaration_copy_plan_is_marked(lodged: dict[str, str], cli: Callable[..., CliResult]) -> None:
    result = cli(
        "declaration",
        "duplicate",
        "--declaration",
        "DECL-1",
        "--number",
        "DECL-6",
        "--shipment",
        "SHP-1",
        "--dry-run",
    )
    assert result.code == 0, result.text
    assert _marked(result.payload)


def test_a_shipment_move_plan_is_marked(seeded: dict[str, str], cli: Callable[..., CliResult]) -> None:
    result = cli("shipment", "arrive", "SHP-1", "--dry-run")
    assert result.code == 0, result.text
    assert _marked(result.payload)
