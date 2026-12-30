"""Finding the quotas that matter: by state, by program, by the day.

A list of every quota ever opened is not a working view: the desk asks for the ones
still open, or the ones a program's rate depends on, or the ones covering today.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _program(cli: Callable[..., CliResult]) -> None:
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
        "2026-01-01",
        "--valid-to",
        "2026-12-31",
    )
    assert added.code == 0, added.text


def _quota(cli: Callable[..., CliResult], *, valid_to: str = "2026-12-31", program: str | None = None) -> str:
    argv = [
        "quota",
        "open",
        "--heading",
        "8471.30",
        "--from",
        "2026-01-01",
        "--to",
        valid_to,
        "--limit",
        "1000",
        "--rate",
        "0%",
    ]
    if program is not None:
        argv += ["--program", program]
    payload = _json(cli(*argv))
    return str(payload["quota"])


class TestFilters:
    def test_the_state_filter_narrows_the_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        assert _json(cli("quota", "list", "--state", "open"))["count"] == 1
        assert cli("quota", "close", quota_id).code == 0
        assert _json(cli("quota", "list", "--state", "open"))["count"] == 0
        assert _json(cli("quota", "list", "--state", "closed"))["count"] == 1

    def test_the_program_filter_narrows_the_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _program(cli)
        _quota(cli)
        _quota(cli, program="P-1")
        assert _json(cli("quota", "list", "--program", "P-1"))["count"] == 1

    def test_the_day_filter_keeps_the_quotas_covering_it(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, valid_to="2026-06-30")
        _quota(cli)
        assert _json(cli("quota", "list", "--on-day", "2026-05-01"))["count"] == 2
        assert _json(cli("quota", "list", "--on-day", "2026-09-01"))["count"] == 1

    def test_the_heading_filter_still_works(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli)
        assert _json(cli("quota", "list", "--heading", "8471.30"))["count"] == 1
        assert _json(cli("quota", "list", "--heading", "2202.10"))["count"] == 0

    def test_an_unknown_program_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("quota", "list", "--program", "NOPE").code != 0

    def test_a_bad_day_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("quota", "list", "--on-day", "soon").code != 0
