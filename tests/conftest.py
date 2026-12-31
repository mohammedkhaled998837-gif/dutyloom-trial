"""Shared fixtures: a fixed clock, a scratch database and a CLI harness.

The CLI harness runs the real entry point with the real argument parser against a
temporary database, so the integration tests exercise the same path an operator
does: parse, call the domain, format, exit.
"""

from __future__ import annotations

import contextlib
import io
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from dutyloom.cli.app import main
from dutyloom.clock import UTC, FixedClock, SystemClock
from dutyloom.domain.context import Repos
from dutyloom.store.db import Store
from dutyloom.store.migrations import apply_migrations
from tests.desk_day import desk_now
from tests.factories import Factories
from tests.fingerprint import fingerprint

PINNED_NOW = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)


@dataclass(frozen=True)
class CliResult:
    """What one CLI invocation produced."""

    code: int
    _payload: dict[str, Any] | None
    text: str

    @property
    def payload(self) -> dict[str, Any]:
        """The parsed JSON body.

        A run that printed no JSON has no body to read, so asking for one fails here with the
        command's own output instead of handing a ``None`` on to the case that reads a field.
        """
        assert self._payload is not None, f"no JSON payload: {self.text[:400]}"
        return self._payload

    @property
    def has_payload(self) -> bool:
        """Whether the run printed a JSON body at all.

        A refused command prints its reason and no body, so this is how a case says so without
        asking for the body itself.
        """
        return self._payload is not None

    def rows(self) -> list[dict[str, Any]]:
        if self._payload is None:
            return []
        rows = self._payload.get("rows", [])
        return [row for row in rows if isinstance(row, dict)]

    def first(self) -> dict[str, Any]:
        rows = self.rows()
        assert rows, f"no rows in payload: {self.text}"
        return rows[0]


@pytest.fixture
def now() -> datetime:
    return PINNED_NOW


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(PINNED_NOW)


@pytest.fixture
def db_fingerprint() -> Callable[[Path], str]:
    """A one-line "did anything move" question for the scratch database."""
    return fingerprint


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "dutyloom.db"
    monkeypatch.setenv("DUTYLOOM_DB_PATH", str(path))
    monkeypatch.setenv("DUTYLOOM_ACTOR", "tester")
    return path


@pytest.fixture
def pinned(monkeypatch: pytest.MonkeyPatch, clock: FixedClock) -> FixedClock:
    """Run the CLI on the suite's instant, for the tests whose answer is a month.

    Most commands do not care what day it is, and the tests that do were written against the wall
    clock. A month-scoped report cannot be written that way: a write-off made "now" lands in whatever
    month the machine thinks it is, and the report for March finds nothing.
    """
    monkeypatch.setenv("DUTYLOOM_NOW", clock.now().isoformat())
    return clock


@pytest.fixture
def cli(database: Path) -> Callable[..., CliResult]:
    """Run the CLI with ``--format json`` and parse the payload."""

    def run(*args: str) -> CliResult:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["--format", "json", *args])
        text = buffer.getvalue()
        payload: dict[str, Any] | None = None
        if text.strip().startswith("{"):
            payload = json.loads(text)
        return CliResult(code=code, _payload=payload, text=text)

    return run


@pytest.fixture
def seeded(cli: Callable[..., CliResult]) -> dict[str, str]:
    """A trader, two headings, a licence and a shipment, ready to declare against."""
    cli(
        "fx",
        "record",
        "--currency",
        "EUR",
        "--rate",
        "1.10",
        "--effective-from",
        "2026-01-01T00:00:00Z",
    )
    cli("trader", "add", "--code", "ACME", "--name", "Acme Imports Ltd")
    laptop = cli(
        "tariff",
        "add",
        "--code",
        "8471.30",
        "--description",
        "Portable computers",
        "--unit",
        "pcs",
        "--basis",
        "ad_valorem",
        "--ad-valorem",
        "8%",
    ).first()
    water = cli(
        "tariff",
        "add",
        "--code",
        "2202.10",
        "--description",
        "Sweetened waters",
        "--unit",
        "l",
        "--basis",
        "specific",
        "--specific",
        "0.35",
        "--restricted",
        "--licence-authority",
        "FOOD-AUTH",
    ).first()
    cli(
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        "2202.10",
        "--authority",
        "FOOD-AUTH",
        "--reference",
        "LIC-9",
        "--from",
        "2026-01-01",
        "--to",
        "2026-12-31",
    )
    shipment = cli(
        "shipment",
        "add",
        "--reference",
        "SHP-1",
        "--trader",
        "ACME",
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-03-01T09:00:00Z",
    ).first()
    return {
        "trader": "ACME",
        "laptop_heading": str(laptop["id"]),
        "water_heading": str(water["id"]),
        "shipment": str(shipment["id"]),
    }


@pytest.fixture
def lodged(cli: Callable[..., CliResult], seeded: dict[str, str]) -> dict[str, str]:
    """A declaration with two lines, lodged and assessed."""
    cli(
        "declaration",
        "create",
        "--number",
        "DECL-1",
        "--shipment",
        "SHP-1",
        "--currency",
        "EUR",
        "--freight",
        "100",
        "--insurance",
        "20",
    )
    cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-1",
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
    )
    cli(
        "declaration",
        "add-line",
        "--declaration",
        "DECL-1",
        "--heading",
        "2202.10",
        "--description",
        "Cans",
        "--quantity",
        "250",
        "--unit-price",
        "0.8",
        "--origin",
        "DE",
        "--licence",
        "LIC-9",
    )
    lodged = cli("declaration", "lodge", "--declaration", "DECL-1")
    cli("declaration", "assess", "--declaration", "DECL-1")
    body = lodged.payload
    assessment = body.get("assessment", {})
    totals = body.get("totals", {})
    return {
        "declaration": "DECL-1",
        "assessment_id": str(assessment.get("id", "")),
        "total": str(totals.get("total", "")),
    }


@pytest.fixture
def make(cli: Callable[..., CliResult], seeded: dict[str, str], clock: FixedClock) -> Factories:
    """Factories for the entities a test needs, on top of the seeded world.

    The factory stamps what it writes with the suite's clock, not the machine's: a payment recorded
    "now" has to land in the month the report is about.
    """
    return Factories(cli, clock)


@pytest.fixture
def later(clock: FixedClock) -> Callable[[int], None]:
    """Move the fixed clock forward, for aging and deadline tests."""

    def advance(days: int) -> None:
        clock.advance(timedelta(days=days))

    return advance


@pytest.fixture
def csv_file(tmp_path: Path) -> Callable[[str, str], Path]:
    """Write a CSV file into the temporary directory."""

    def write(name: str, body: str) -> Path:
        path = tmp_path / name
        path.write_text(body.strip() + "\n", encoding="utf-8")
        return path

    return write


@pytest.fixture(autouse=True)
def _desk_day(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start the program's one wall clock on the suite's day; see ``tests/desk_day.py``."""
    monkeypatch.setattr(SystemClock, "now", lambda _self: desk_now())


@pytest.fixture(autouse=True)
def _no_ambient_config(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep the developer's own environment out of the tests."""
    for key in ("DUTYLOOM_PAGE_SIZE", "DUTYLOOM_OUTPUT", "DUTYLOOM_JSON_LOGS"):
        monkeypatch.delenv(key, raising=False)
    yield


@pytest.fixture
def repos(database: Path, clock: FixedClock) -> Iterator[Repos]:
    """A repository bundle on the scratch database, inside one transaction.

    Store-level tests use this when the behaviour under test is the persistence
    itself rather than a command: a plan's instalments, an allocation cap, a
    conditional write. It commits on exit, exactly as a command would.
    """
    with Store(database, clock=clock) as store:
        apply_migrations(store, actor="tester")
        with store.transaction("tester") as session:
            yield Repos.of(session)
