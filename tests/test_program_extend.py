"""``program show`` and ``program extend``: an agreement renewed."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _program(cli: Callable[..., CliResult], *, valid_to: str = "2026-12-31") -> None:
    added = cli(
        "program",
        "add",
        "--code",
        "P-1",
        "--name",
        "Program one",
        "--agreement",
        "A-1",
        "--reduced-rate",
        "0%",
        "--origins",
        "DE,FR",
        "--valid-from",
        "2026-01-01",
        "--valid-to",
        valid_to,
    )
    assert added.code == 0, added.text


class TestShowProgram:
    def test_a_program_reads_with_its_origins_and_period(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        payload = _json(cli("program", "show", "P-1"))
        assert payload["code"] == "P-1"
        assert payload["agreement"] == "A-1"
        assert payload["origin_countries"] == ["DE", "FR"]
        assert payload["valid_to"] == "2026-12-31"
        assert payload["usable"] is True
        assert payload["days_left"] >= 0

    def test_an_expired_program_is_not_usable(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = cli(
            "program",
            "add",
            "--code",
            "P-1",
            "--name",
            "Program one",
            "--agreement",
            "A-1",
            "--reduced-rate",
            "0%",
            "--origins",
            "DE",
            "--valid-from",
            "2024-01-01",
            "--valid-to",
            "2025-12-31",
        )
        assert added.code == 0, added.text
        payload = _json(cli("program", "show", "P-1"))
        assert payload["usable"] is False
        assert payload["days_left"] < 0

    def test_an_inactive_program_is_not_usable(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        assert cli("program", "deactivate", "P-1").code == 0
        assert _json(cli("program", "show", "P-1"))["usable"] is False

    def test_the_quotas_under_the_program_are_counted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        assert _json(cli("program", "show", "P-1"))["quotas"] == 0
        opened = cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
            "--limit",
            "100",
            "--rate",
            "0%",
            "--program",
            "P-1",
        )
        assert opened.code == 0, opened.text
        payload = _json(cli("program", "show", "P-1"))
        assert payload["quotas"] == 1
        assert payload["quota_remaining"] == "100.000"

    def test_an_unknown_program_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("program", "show", "NOPE").code != 0


class TestExtendProgram:
    def test_the_last_day_moves_forward(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _program(cli)
        extended = _json(cli("program", "extend", "P-1", "--to", "2028-12-31"))
        assert extended["valid_to"] == "2028-12-31"
        assert extended["valid_from"] == "2026-01-01"

    def test_the_rate_and_origins_stay(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _program(cli)
        extended = _json(cli("program", "extend", "P-1", "--to", "2028-12-31"))
        assert extended["reduced_rate"] == "0%"
        assert extended["origin_countries"] == ["DE", "FR"]

    def test_a_shortening_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _program(cli)
        assert cli("program", "extend", "P-1", "--to", "2026-06-30").code != 0
        assert _json(cli("program", "show", "P-1"))["valid_to"] == "2026-12-31"

    def test_the_same_last_day_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        assert cli("program", "extend", "P-1", "--to", "2026-12-31").code != 0

    def test_a_bad_date_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _program(cli)
        assert cli("program", "extend", "P-1", "--to", "soon").code != 0

    def test_the_extension_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        assert cli("program", "extend", "P-1", "--to", "2028-12-31").code == 0
        rows = _json(cli("audit", "list", "--entity", "preference_program"))["rows"]
        assert any(row["action"] == "extend" for row in rows)
