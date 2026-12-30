"""Recording a day's receipts from a bank export.

Every row is checked before any of them is recorded, and a receipt already in the book is
refused rather than doubled.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _file(tmp_path: Path, rows: list[str], name: str = "bank.csv") -> Path:
    path = tmp_path / name
    path.write_text("trader,amount,method,received_at,reference\n" + "\n".join(rows) + "\n")
    return path


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


class TestImport:
    def test_a_batch_records_one_payment_per_row(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,transfer,{_now()},TRX-1", f"ACME,50.00,cash,{_now()},TRX-2"])
        payload = _json(cli("data", "import-payments", str(path)))
        assert payload["recorded"] == 2
        assert payload["total"] == "$150.00"

    def test_the_money_is_in_the_book_afterwards(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,transfer,{_now()},TRX-1"])
        _json(cli("data", "import-payments", str(path)))
        assert _json(cli("payment", "list", "--trader", "ACME"))["rows"][0]["amount"] == "$100.00"

    def test_a_dry_run_records_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,transfer,{_now()},TRX-1"])
        payload = _json(cli("data", "import-payments", str(path), "--dry-run"))
        assert payload["would_record"] == 1
        assert _json(cli("payment", "list", "--trader", "ACME"))["rows"] == []

    def test_the_money_can_be_recorded_without_settling(
        self, cli: Callable[..., CliResult], lodged: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,transfer,{_now()},TRX-1"])
        _json(cli("data", "import-payments", str(path), "--no-allocate"))
        assert _json(cli("report", "unapplied"))["total"] == "$100.00"

    def test_the_import_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,transfer,{_now()},TRX-1"])
        _json(cli("data", "import-payments", str(path)))
        rows = _json(cli("audit", "list", "--entity", "payment"))["rows"]
        assert any(row["action"] == "import" for row in rows)


class TestRefusals:
    def test_an_unknown_trader_stops_the_batch(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,transfer,{_now()},TRX-1", f"NOPE,50.00,cash,{_now()},TRX-2"])
        assert cli("data", "import-payments", str(path)).code != 0
        assert _json(cli("payment", "list", "--trader", "ACME"))["rows"] == []

    def test_the_same_receipt_twice_in_one_file_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        stamp = _now()
        path = _file(tmp_path, [f"ACME,100.00,transfer,{stamp},TRX-1", f"ACME,100.00,transfer,{stamp},TRX-1"])
        assert cli("data", "import-payments", str(path)).code != 0

    def test_importing_the_same_export_twice_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        stamp = _now()
        first = _file(tmp_path, [f"ACME,100.00,transfer,{stamp},TRX-1"], name="first.csv")
        _json(cli("data", "import-payments", str(first)))
        second = _file(tmp_path, [f"ACME,100.00,transfer,{stamp},TRX-1"], name="second.csv")
        assert cli("data", "import-payments", str(second)).code != 0

    def test_a_negative_amount_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,-100.00,transfer,{_now()},TRX-1"])
        assert cli("data", "import-payments", str(path)).code != 0

    def test_an_unknown_method_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _file(tmp_path, [f"ACME,100.00,barter,{_now()},TRX-1"])
        assert cli("data", "import-payments", str(path)).code != 0
