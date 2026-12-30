"""``payment allocate --dry-run``: what applying the money would settle, before it does."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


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


class TestPreview:
    def test_the_plan_names_the_declaration_and_the_amount(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(cli("payment", "allocate", "--payment", payment_id, "--dry-run"))
        assert payload["dry_run"] is True
        assert payload["rows"][0]["declaration"] == "DECL-1"
        assert payload["rows"][0]["amount"] == "$889.83"

    def test_nothing_is_written(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        _json(cli("payment", "allocate", "--payment", payment_id, "--dry-run"))
        shown = _json(cli("payment", "show", "--payment", payment_id))["rows"][0]
        assert shown["allocations"] == []
        assert shown["unallocated"] == "$889.83"

    def test_a_cap_plans_part_of_the_credit(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(cli("payment", "allocate", "--payment", payment_id, "--dry-run", "--max", "100"))
        assert payload["rows"][0]["amount"] == "$100.00"
        assert payload["unallocated"] == "$789.83"

    def test_a_fully_covered_charge_is_reported_as_settled(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(cli("payment", "allocate", "--payment", payment_id, "--dry-run"))
        assert payload["settled_declarations"] == ["DECL-1"]

    def test_a_cap_below_the_balance_settles_nothing(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        payload = _json(cli("payment", "allocate", "--payment", payment_id, "--dry-run", "--max", "100"))
        assert payload["settled_declarations"] == []


class TestApplying:
    def test_a_cap_applies_that_much_and_keeps_the_rest(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        applied = _json(cli("payment", "allocate", "--payment", payment_id, "--max", "100"))
        assert applied["rows"][0]["amount"] == "$100.00"
        shown = _json(cli("payment", "show", "--payment", payment_id))["rows"][0]
        assert shown["unallocated"] == "$789.83"

    def test_the_capped_money_can_be_applied_afterwards(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "889.83", "TRX-1")
        _json(cli("payment", "allocate", "--payment", payment_id, "--max", "100"))
        rest = _json(cli("payment", "allocate", "--payment", payment_id))
        assert rest["unallocated"] == "$0.00"


class TestRefusals:
    def test_a_cap_above_the_unapplied_money_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        payment_id = _pay(cli, "100.00", "TRX-2")
        assert cli("payment", "allocate", "--payment", payment_id, "--dry-run", "--max", "500").code != 0

    def test_a_payment_with_nothing_to_allocate_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        paid = cli(
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "889.83",
            "--method",
            "transfer",
            "--reference",
            "TRX-3",
            "--received-at",
            datetime.now(tz=UTC).isoformat(),
        )
        assert paid.code == 0, paid.text
        assert paid.payload is not None
        payment_id = str(paid.payload["payment"]["id"])
        assert cli("payment", "allocate", "--payment", payment_id, "--dry-run").code != 0
