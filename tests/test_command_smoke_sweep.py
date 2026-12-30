"""Every command, run once with the fewest legal arguments, and required to answer.

A command can be wired to the parser, documented, and still explode the first time
anyone runs it: an option read before it exists, a parameter renamed in the body,
a TypeError from a call that drifted. A sweep that builds the smallest legal argv
from the parser itself catches that for every command at once, including the ones
added after this file was written.

Answering is the bar, not succeeding: exit 0, 1 or 2 with something printed is an
answer. An exception escaping the command is not.
"""

from __future__ import annotations

import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Any

import click
import pytest

from dutyloom.cli.app import cli, main

pytestmark = pytest.mark.slow


def _leaf_commands() -> list[tuple[str, ...]]:
    found: list[tuple[str, ...]] = []

    def walk(group: click.Group, prefix: tuple[str, ...]) -> None:
        for name, command in sorted(group.commands.items()):
            path = (*prefix, name)
            if isinstance(command, click.Group):
                walk(command, path)
            else:
                found.append(path)

    walk(cli, ())
    return found


# Names a command uses for records that exist in the seeded ledger. Filling these
# from the seed is what makes the sweep reach the working path of a command rather
# than stopping at "no trader with that code".
SEEDED = {
    "trader": "ACME",
    "trader_code": "ACME",
    "shipment": "SHP-1",
    "declaration": "DECL-1",
    "number": "DECL-1",
    "heading": "8471.30",
    "code": "8471.30",
    "currency": "EUR",
    "bond": "BOND-1",
    "kind": "surety",
    "method": "transfer",
    "reason": "sweep",
    "notes": "sweep",
    "reference": "S-1",
    "month": "2026-03",
    "from": "2026-01-01",
    "to": "2026-12-31",
    "first_due": "2026-03-01",
    "since": "2026-01-01T00:00:00Z",
    "until": "2026-12-31T00:00:00Z",
    "received_at": "2026-03-01T00:00:00Z",
    "effective_from": "2026-01-01T00:00:00Z",
    "valid_from": "2026-01-01T00:00:00Z",
    "valid_until": "2027-01-01T00:00:00Z",
    "arrival": "2026-03-01T00:00:00Z",
    "destination": "SA",
    "origin": "DE",
    "description": "Laptops",
    "unit": "pcs",
    "basis": "ad_valorem",
    "ad_valorem": "8%",
    "rate": "8%",
    "limit": "5000",
    "quantity": "1",
    "unit_price": "100",
    "amount": "10.00",
    "export_reference": "EXP-1",
    "authority": "CUSTOMS",
}


def _value_for(param: click.Parameter, scratch: Path) -> str:
    """The smallest value the parser will accept for one parameter."""
    if param.name in SEEDED:
        return SEEDED[param.name]
    kind = param.type
    ranged = (click.types.IntRange, click.types.FloatRange)
    numbers = (click.types.IntParamType, click.types.FloatParamType)
    by_type: tuple[tuple[tuple[type, ...], str], ...] = (
        ((click.Choice,), ""),
        (ranged, "min"),
        (numbers, "1"),
        ((click.Path,), "path"),
        ((click.types.UUIDParameterType,), "00000000-0000-0000-0000-000000000000"),
    )
    for kinds, marker in by_type:
        if not isinstance(kind, kinds):
            continue
        if marker == "":
            return str(kind.choices[0])
        if marker == "min":
            minimum = getattr(kind, "min", None)
            return str(minimum if minimum is not None else 1)
        if marker == "path":
            return str(scratch / "path")
        return marker
    return "x"


def _argv_for(command: click.Command, scratch: Path) -> list[str]:
    """The fewest legal arguments, read from the command's own parser."""
    argv: list[str] = []
    for param in command.params:
        if not param.required:
            continue
        value = _value_for(param, scratch)
        if isinstance(param, click.Option):
            argv.extend([param.opts[0], value])
        else:
            argv.append(value)
    return argv


def _run_all(argv_list: list[tuple[str, ...]]) -> None:
    """Run each command with its output swallowed: the sweep only needs the rows."""
    for argv in argv_list:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            main(list(argv))


def _ledger_pieces() -> list[tuple[str, ...]]:
    """The rate, the trader, the tariff, the shipment, the bond and one declaration."""
    return [
        ("fx", "record", "--currency", "EUR", "--rate", "1.10", "--effective-from", "2026-01-01T00:00:00Z"),
        ("trader", "add", "--code", "ACME", "--name", "Acme Imports Ltd"),
        (
            "tariff",
            "add",
            "--code",
            "8471.30",
            "--description",
            "Laptops",
            "--unit",
            "pcs",
            "--basis",
            "ad_valorem",
            "--ad-valorem",
            "8%",
        ),
        (
            "shipment",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "S-1",
            "--origin",
            "DE",
            "--arrival",
            "2026-03-01T00:00:00Z",
        ),
        ("declaration", "create", "--number", "DECL-1", "--shipment", "SHP-1", "--currency", "EUR"),
        (
            "declaration",
            "add-line",
            "--declaration",
            "DECL-1",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        ),
        ("declaration", "lodge", "--declaration", "DECL-1"),
        ("declaration", "assess", "--declaration", "DECL-1"),
        (
            "bond",
            "add",
            "--trader",
            "ACME",
            "--reference",
            "BOND-1",
            "--kind",
            "surety",
            "--limit",
            "5000",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        ),
    ]


def _paid_declaration() -> list[tuple[str, ...]]:
    """A second declaration, a quota and a licence, so the paid views have a charge."""
    return [
        ("declaration", "create", "--number", "DECL-2", "--shipment", "SHP-1", "--currency", "EUR"),
        (
            "declaration",
            "add-line",
            "--declaration",
            "DECL-2",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "1",
            "--unit-price",
            "100",
            "--origin",
            "DE",
        ),
        ("declaration", "lodge", "--declaration", "DECL-2"),
        ("declaration", "assess", "--declaration", "DECL-2"),
        (
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--limit",
            "100",
            "--rate",
            "2%",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
        ),
        (
            "licence",
            "add",
            "--trader",
            "ACME",
            "--heading",
            "8471.30",
            "--authority",
            "CUSTOMS",
            "--reference",
            "LIC-1",
            "--valid-from",
            "2026-01-01T00:00:00Z",
            "--valid-until",
            "2027-01-01T00:00:00Z",
        ),
    ]


def _seed(database: Path, scratch: Path) -> dict[str, str]:
    """A ledger with one of everything, so a command can reach its working path.

    The identifiers a command asks for are read back from the commands that create
    them, so the sweep fills `--payment` or `--plan` with something that exists
    rather than with a placeholder the command has to refuse.
    """
    if database.exists():
        return dict(SEEDED)
    _run_all(_ledger_pieces())
    _run_all(_paid_declaration())
    SEEDED["assessment"] = _assessment_of("DECL-2")
    SEEDED["plan"] = _opened_plan(SEEDED["assessment"])
    SEEDED["payment"] = _recorded_payment()
    return dict(SEEDED)


def _json_of(argv: tuple[str, ...]) -> dict[str, Any]:
    out = StringIO()
    with redirect_stdout(out), redirect_stderr(StringIO()):
        main(["--format", "json", *argv])
    try:
        payload = json.loads(out.getvalue())
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _assessment_of(number: str) -> str:
    payload = _json_of(("declaration", "show", "--declaration", number))
    rows = payload.get("rows") or []
    if rows and isinstance(rows[0], dict):
        assessments = rows[0].get("assessments") or []
        if assessments:
            return str(assessments[-1]["id"])
    return ""


def _opened_plan(assessment_id: str) -> str:
    payload = _json_of(
        (
            "payment",
            "plan-open",
            "--assessment",
            assessment_id,
            "--instalments",
            "2",
            "--first-due",
            "2026-04-01",
        )
    )
    return str(payload.get("plan", ""))


def _recorded_payment() -> str:
    payload = _json_of(
        (
            "payment",
            "record",
            "--trader",
            "ACME",
            "--amount",
            "10.00",
            "--method",
            "transfer",
            "--received-at",
            "2026-03-02T09:30:00Z",
            "--reference",
            "SMOKE-1",
            "--no-allocate",
        )
    )
    payment = payload.get("payment")
    return str(payment["id"]) if isinstance(payment, dict) else ""


def _label(path: tuple[str, ...]) -> str:
    return " ".join(path)


class TestEveryCommandAnswers:
    @pytest.mark.parametrize("path", _leaf_commands(), ids=_label)
    def test_the_command_answers_instead_of_raising(
        self, path: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DUTYLOOM_ACTOR", "tester")
        database = tmp_path / "smoke.db"
        monkeypatch.setenv("DUTYLOOM_DB_PATH", str(database))
        _seed(database, tmp_path)
        monkeypatch.setenv("DUTYLOOM_LOG_LEVEL", "error")
        monkeypatch.setenv("DUTYLOOM_BACKUP_DIR", str(tmp_path / "backups"))

        command = cli
        for part in path:
            assert isinstance(command, click.Group)
            command = command.commands[part]
        argv = [*path, *_argv_for(command, tmp_path)]

        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            # main() is what a user runs: it translates a DutyloomError into an exit
            # status and a message, so anything that escapes it is a real crash.
            status = main(argv)
        printed = (out.getvalue() + err.getvalue()).strip()
        assert status in {0, 1, 2}, f"{' '.join(path)} exited {status}"
        assert printed, f"{' '.join(path)} printed nothing"
