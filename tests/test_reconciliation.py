"""Matching a bank statement against the payments the ledger recorded."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from dutyloom.domain.reconciliation import MatchKind, StatementLine, normalise_reference
from dutyloom.errors import DutyloomError, ErrorCode
from dutyloom.io.statement_import import read_statement
from dutyloom.money import Money
from tests.conftest import CliResult


def _line(row: int, when: str, amount: str, reference: str | None = None) -> StatementLine:
    return StatementLine(
        number=row,
        value_date=date.fromisoformat(when),
        amount=Money.from_decimal(Decimal(amount)),
        reference=reference,
    )


def _pay(cli: Callable[..., CliResult], amount: str, received: str, reference: str) -> None:
    result = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        amount,
        "--method",
        "transfer",
        "--received-at",
        received,
        "--reference",
        reference,
        "--no-allocate",
    )
    assert result.code == 0, result.text


def _statement(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "statement.csv"
    path.write_text(body, encoding="utf-8")
    return path


class TestNormaliseReference:
    @pytest.mark.parametrize(
        "raw",
        ["DUTY/DECL-1", "duty decl 1", " duty_decl_1 ", "DUTYDECL1"],
    )
    def test_punctuation_does_not_change_a_reference(self, raw: str) -> None:
        assert normalise_reference(raw) == "DUTYDECL1"

    def test_an_absent_reference_folds_to_nothing(self) -> None:
        assert normalise_reference(None) == ""


class TestStatementImport:
    def test_a_statement_reads_in_file_order(self, tmp_path: Path) -> None:
        path = _statement(
            tmp_path,
            "value_date,amount,reference\n2026-03-02,120.50,DUTY/DECL-1\n2026-03-04,80,DUTY/DECL-2\n",
        )
        lines = read_statement(path)
        assert [line.number for line in lines] == [2, 3]
        assert lines[0].amount.cents == 12050
        assert lines[1].reference == "DUTY/DECL-2"

    def test_a_bad_date_fails_the_file(self, tmp_path: Path) -> None:
        path = _statement(tmp_path, "value_date,amount\n02/03/2026,10\n")
        with pytest.raises(DutyloomError) as caught:
            read_statement(path)
        assert caught.value.code is ErrorCode.IMPORT_ROW_INVALID

    def test_a_return_is_signed_and_zero_is_refused(self, tmp_path: Path) -> None:
        path = _statement(tmp_path, "value_date,amount\n2026-03-02,-10\n")
        assert read_statement(path)[0].amount.cents == -1000
        path = _statement(tmp_path, "value_date,amount\n2026-03-02,0\n")
        with pytest.raises(DutyloomError) as caught:
            read_statement(path)
        assert caught.value.code is ErrorCode.IMPORT_ROW_INVALID

    def test_an_empty_statement_is_refused(self, tmp_path: Path) -> None:
        path = _statement(tmp_path, "value_date,amount\n")
        with pytest.raises(DutyloomError) as caught:
            read_statement(path)
        assert caught.value.code is ErrorCode.IMPORT_ABORTED


class TestReconcile:
    def test_a_reference_and_amount_agreeing_is_a_match(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "120.50", "2026-03-02T10:00:00Z", "DUTY/DECL-1")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-02,120.50,duty decl 1\n")
        result = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        assert result.code == 0, result.text
        assert result.payload is not None
        assert result.payload["counts"]["matched"] == 1
        assert result.payload["balanced"] is True

    def test_an_amount_alone_is_probable_not_matched(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "75.00", "2026-03-03T10:00:00Z", "DUTY/X")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-03,75.00,DUTY/OTHER\n")
        result = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        assert result.payload is not None
        assert result.payload["counts"]["probable"] == 1
        assert result.payload["balanced"] is True

    def test_a_reference_with_the_wrong_amount_is_an_exception(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "75.00", "2026-03-03T10:00:00Z", "DUTY/DECL-9")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-03,57.00,DUTY/DECL-9\n")
        result = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["counts"]["amount_mismatch"] == 1
        assert result.payload["balanced"] is False

    def test_two_payments_on_one_amount_are_never_guessed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "60.00", "2026-03-05T09:00:00Z", "DUTY/A")
        _pay(cli, "60.00", "2026-03-05T15:00:00Z", "DUTY/B")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-05,60.00,DUTY/C\n")
        result = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        assert result.payload is not None
        assert result.payload["counts"]["ambiguous"] == 1

    def test_a_payment_the_bank_never_saw_is_reported(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "40.00", "2026-03-06T09:00:00Z", "DUTY/ONLY")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-06,99.00,DUTY/NONE\n")
        result = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        assert result.payload is not None
        assert result.payload["counts"]["unrecorded_payment"] == 1
        assert result.payload["counts"]["unmatched_statement"] == 1

    def test_the_tolerance_widens_the_window(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "55.00", "2026-03-10T09:00:00Z", "DUTY/LATE")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-02,55.00,DUTY/LATE\n")
        narrow = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        wide = cli(
            "payment",
            "reconcile",
            "--trader",
            "ACME",
            "--file",
            str(path),
            "--tolerance-days",
            "10",
        )
        assert narrow.payload is not None
        assert wide.payload is not None
        assert narrow.payload["counts"]["unmatched_statement"] == 1
        assert wide.payload["counts"]["matched"] == 1

    def test_an_unknown_trader_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _statement(tmp_path, "value_date,amount\n2026-03-02,10.00\n")
        result = cli("payment", "reconcile", "--trader", "NOBODY", "--file", str(path))
        assert result.code == 2

    def test_a_negative_tolerance_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _statement(tmp_path, "value_date,amount\n2026-03-02,10.00\n")
        result = cli(
            "payment", "reconcile", "--trader", "ACME", "--file", str(path), "--tolerance-days", "-1"
        )
        assert result.code == 2

    def test_the_kinds_are_listed_in_the_payload(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        _pay(cli, "120.50", "2026-03-02T10:00:00Z", "DUTY/DECL-1")
        path = _statement(tmp_path, "value_date,amount,reference\n2026-03-02,120.50,DUTY/DECL-1\n")
        result = cli("payment", "reconcile", "--trader", "ACME", "--file", str(path))
        assert result.payload is not None
        assert set(result.payload["counts"]) == {kind.value for kind in MatchKind}
