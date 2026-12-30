"""An unknown program code is refused the same way at every door.

The lookup was written out six times: in the quote, in the line editor, in the line command, in
two program commands and in the CSV import. Each copy carried its own refusal, so the same typo
could be answered two different ways depending on which command the broker used.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult


class TestTheStoreOwnsTheRefusal:
    def test_the_repo_names_the_code(self, repos: Repos) -> None:
        programs = repos.programs
        with pytest.raises(DutyloomError) as caught:
            programs.require_by_code("NOPE")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["code"] == "NOPE"

    def test_the_lookup_still_answers_none(self, repos: Repos) -> None:
        assert repos.programs.find_by_code("NOPE") is None


class TestEveryDoorSaysTheSameThing:
    def test_program_show(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("program", "show", "NOPE").code == 2

    def test_program_extend(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("program", "extend", "NOPE", "--valid-to", "2027-01-01").code == 2

    def test_a_line_claiming_a_program_that_does_not_exist(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-P",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        added = cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-P",
            "--heading",
            "8471.30",
            "--description",
            "Laptops",
            "--quantity",
            "1",
            "--unit-price",
            "10",
            "--origin",
            "DE",
            "--program",
            "NOPE",
        )
        assert added.code == 2

    def test_a_quote_claiming_a_program_that_does_not_exist(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("tariff", "quote", "--heading", "8471.30", "--program", "NOPE").code == 2

    def test_the_csv_import_refuses_the_same_code(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        cli(
            "declaration",
            "create",
            "--number",
            "DECL-Q",
            "--shipment",
            "SHP-1",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        path = tmp_path / "lines.csv"
        path.write_text(
            "heading,description,quantity,unit_price,origin,program\n8471.30,Laptops,1,10,DE,NOPE\n",
            encoding="utf-8",
        )
        result = cli("data", "import-lines", "--declaration", "DECL-Q", str(path))
        assert result.code == 2
