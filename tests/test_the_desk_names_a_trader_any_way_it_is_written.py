"""The desk types what is on the paper: a code, a name, in whatever case it was written.

A filter that only matched the code, exactly, refused "acme" and "Acme Imports Ltd" for an
account registered as "ACME" - and the report then read as if the account had no history.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult


class TestNamingATrader:
    def test_the_code_in_any_case_finds_the_account(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        lower = cli("report", "statement", "--trader", "acme", "--since", "2026-01-01T00:00:00Z")
        upper = cli("report", "statement", "--trader", "ACME", "--since", "2026-01-01T00:00:00Z")
        assert lower.code == 0, lower.text
        assert lower.payload == upper.payload

    def test_the_name_finds_the_account(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        # The seeded account is registered under its code and a name; the name is what a broker
        # reads off the invoice.
        shown = cli("trader", "show", "ACME").payload
        assert shown is not None
        name = shown["rows"][0]["name"]
        by_name = cli("report", "statement", "--trader", str(name), "--since", "2026-01-01T00:00:00Z")
        by_code = cli("report", "statement", "--trader", "ACME", "--since", "2026-01-01T00:00:00Z")
        assert by_name.code == 0, by_name.text
        assert by_name.payload == by_code.payload

    def test_an_unknown_name_is_refused_and_says_what_it_looked_for(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        refused = cli("report", "statement", "--trader", "Nobody At All")
        said = capsys.readouterr()
        assert refused.code == 2
        assert "code or name" in said.err, said.err

    def test_a_name_shared_by_two_accounts_is_ambiguous(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert cli("trader", "add", "--code", "TWIN-1", "--name", "Twin Trading").code == 0
        assert cli("trader", "add", "--code", "TWIN-2", "--name", "Twin Trading").code == 0
        refused = cli("report", "statement", "--trader", "Twin Trading")
        said = capsys.readouterr()
        assert refused.code == 2
        assert "more than one trader" in said.err, said.err
        assert "TWIN-1" in said.err, said.err
        assert "TWIN-2" in said.err, said.err
