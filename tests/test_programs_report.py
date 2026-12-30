"""``report programs``: the register, not just the claims.

The report exists because a program nobody claimed is the interesting row: the goods
went in paying full duty while a reduced rate sat available. These tests pin that a
zero row survives, that the rate a claim implies is computed from the money rather
than restated from the program, and that the window really narrows the claims.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from dutyloom.reports import programs
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _add_program(cli: Callable[..., CliResult], code: str = "PREF-1") -> None:
    added = cli(
        "program",
        "add",
        "--code",
        code,
        "--name",
        f"Agreement {code}",
        "--agreement",
        f"AGR-{code}",
        "--reduced-rate",
        "2%",
        "--origins",
        "DE",
        "--valid-from",
        "2026-01-01",
        "--valid-to",
        "2026-12-31",
    )
    assert added.code == 0, added.text


def _claim(cli: Callable[..., CliResult], number: str = "DECL-1") -> None:
    made = cli(
        "declaration",
        "create",
        "--number",
        number,
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        "100",
        "--insurance",
        "20",
    )
    assert made.code == 0, made.text
    line = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        "10",
        "--unit-price",
        "900",
        "--origin",
        "DE",
        "--program",
        "PREF-1",
        "--certificate",
        "CERT-1",
    )
    assert line.code == 0, line.text
    lodged = cli("declaration", "lodge", "--declaration", number)
    assert lodged.code == 0, lodged.text


class TestStatusOfRate:
    def test_no_value_implies_no_rate(self) -> None:
        line = programs.ProgramLine(
            code="PREF-1",
            name="Agreement",
            agreement="AGR-1",
            declarations=0,
            lines=0,
            customs_value=programs.Money.zero(),
            duty=programs.Money.zero(),
            last_claimed_at=None,
        )
        assert line.effective_rate_bp == 0

    def test_a_claim_implies_its_rate(self) -> None:
        line = programs.ProgramLine(
            code="PREF-1",
            name="Agreement",
            agreement="AGR-1",
            declarations=1,
            lines=1,
            customs_value=programs.Money(100_000),
            duty=programs.Money(2_000),
            last_claimed_at=None,
        )
        assert line.effective_rate_bp == 200


class TestRegister:
    def test_an_empty_register_lists_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "programs"))
        assert payload["rows"] == []
        assert payload["duty_total"] == "$0.00"
        assert payload["claimed_programs"] == 0

    def test_a_program_nobody_claimed_still_appears(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _add_program(cli)
        payload = _json(cli("report", "programs"))
        assert [row["code"] for row in payload["rows"]] == ["PREF-1"]
        assert payload["rows"][0]["lines"] == 0
        assert payload["rows"][0]["last_claimed_at"] is None
        assert payload["idle_programs"] == 1


class TestClaimedProgram:
    @pytest.fixture
    def payload(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> dict[str, Any]:
        _add_program(cli)
        _claim(cli)
        return _json(cli("report", "programs"))

    def test_the_claim_carries_its_line_and_value(self, payload: dict[str, Any]) -> None:
        row = payload["rows"][0]
        assert row["declarations"] == 1
        assert row["lines"] == 1
        assert row["customs_value"] == "$10,032.00"

    def test_the_rate_is_derived_from_the_money(self, payload: dict[str, Any]) -> None:
        row = payload["rows"][0]
        assert 0 < row["effective_rate_bp"] < 1_000

    def test_the_last_claim_is_dated(self, payload: dict[str, Any]) -> None:
        assert payload["rows"][0]["last_claimed_at"] is not None

    def test_the_report_counts_what_was_claimed(self, payload: dict[str, Any]) -> None:
        assert payload["claimed_programs"] == 1
        assert payload["idle_programs"] == 0


class TestWindow:
    def test_a_window_before_the_lodgement_leaves_the_claim_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _add_program(cli)
        _claim(cli)
        payload = _json(cli("report", "programs", "--until", "2000-01-01T00:00:00Z"))
        assert payload["rows"][0]["lines"] == 0
        assert payload["idle_programs"] == 1

    def test_the_window_is_echoed_back(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        payload = _json(
            cli(
                "report",
                "programs",
                "--since",
                "2026-01-01T00:00:00Z",
                "--until",
                "2026-12-31T00:00:00Z",
            )
        )
        assert payload["since"] == "2026-01-01T00:00:00Z"
        assert payload["until"] == "2026-12-31T00:00:00Z"


class TestCommand:
    def test_it_refuses_a_limit_below_one(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("report", "programs", "--limit", "0")
        assert result.code != 0

    def test_build_reads_the_whole_register(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _add_program(cli)
        payload = _json(cli("report", "programs"))
        assert payload["rows"][0]["agreement"] == "AGR-PREF-1"
        assert payload["rows"][0]["name"] == "Agreement PREF-1"
