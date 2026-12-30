"""The sweep's dry run and the sweep itself answer the same question.

A dry run that lists a declaration the money would never reach is worse than no dry run, so the
plan is read from the same walk the real run makes rather than a second guess at it.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, cast

import click

from dutyloom.clock import UTC
from tests.conftest import CliResult
from tests.factories import Factories


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _pay(cli: Callable[..., CliResult], amount: str, reference: str) -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--reference",
        reference,
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
        "--no-allocate",
    )
    assert paid.code == 0, paid.text
    assert paid.payload is not None
    return str(paid.payload["payment"]["id"])


def _draft(cli: Callable[..., CliResult], number: str, price: str) -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptop",
        "--quantity",
        "1",
        "--unit-price",
        price,
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text


class TestThePlanMatchesTheRun:
    def test_a_plan_and_a_sweep_agree_on_what_is_applied(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-1")
        plan = _json(cli("payment", "allocate-held", "--dry-run"))
        swept = _json(cli("payment", "allocate-held"))
        assert plan["applied"] == swept["applied"]

    def test_the_plan_names_only_the_charges_the_money_reaches(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _draft(cli, "DECL-2", "500")
        _pay(cli, "100.00", "TRX-1")
        plan = _json(cli("payment", "allocate-held", "--dry-run"))
        row = plan["rows"][0]
        assert row["declarations"] == ["DECL-1"]

    def test_the_plan_leaves_the_rest_on_the_payment(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-1")
        row = _json(cli("payment", "allocate-held", "--dry-run"))["rows"][0]
        assert row["applied"] == "$100.00"
        assert row["left"] == "$0.00"

    def test_a_payment_with_nothing_to_claim_is_skipped_in_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _pay(cli, "100.00", "TRX-1")
        plan = _json(cli("payment", "allocate-held", "--dry-run"))
        run = _json(cli("payment", "allocate-held"))
        assert plan["skipped"] == run["skipped"] == 1

    def test_the_dry_run_writes_nothing(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "100.00", "TRX-1")
        _json(cli("payment", "allocate-held", "--dry-run"))
        shown = _json(cli("payment", "show", "--payment", payment_id))["rows"][0]
        assert shown["allocations"] == []


class TestOneRow:
    """The dry run and the real run write the same row, because they write it once."""

    def test_the_row_is_built_in_one_place(self) -> None:
        from dutyloom.domain import allocation_sweep

        assert hasattr(allocation_sweep, "_record")

    def test_a_payment_with_nothing_to_claim_is_skipped(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.trader(code="QUIET")
        make.payment(trader="QUIET", amount="50.00")
        planned = cli("payment", "allocate-held", "--dry-run")
        real = cli("payment", "allocate-held")
        assert planned.payload["skipped_rows"] == real.payload["skipped_rows"]
        assert planned.payload["payments"] == real.payload["payments"]


class TestThePlans:
    def test_the_two_doors_offer_one(self) -> None:
        from dutyloom.cli.app import cli

        assert any(
            p.name == "dry_run" for p in cast(click.Group, cli.commands["bond"]).commands["expire"].params
        )
        assert any(
            p.name == "dry_run"
            for p in cast(click.Group, cli.commands["declaration"]).commands["copy-documents"].params
        )

    def test_a_planned_sweep_leaves_the_bonds(self, cli: Callable[..., CliResult], make: Factories) -> None:
        make.bond(valid_until="2026-01-31T00:00:00Z")
        planned = cli("bond", "expire", "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert planned.payload["expired"] == 1
        assert cli("bond", "expire").payload["expired"] == 1

    def test_a_planned_copy_leaves_the_papers_off(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.declaration()
        make.document(number, reference="INV-1")
        other = make.declaration()
        planned = cli("declaration", "copy-documents", "--declaration", other, "--from", number, "--dry-run")
        assert planned.code == 0
        assert planned.payload["dry_run"] is True
        assert cli("declaration", "documents", other).payload["rows"] == []

    def test_the_write_copies_them(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        make.document(number, reference="INV-1")
        other = make.declaration()
        assert cli("declaration", "copy-documents", "--declaration", other, "--from", number).code == 0
        assert len(cli("declaration", "documents", other).payload["rows"]) == 1
