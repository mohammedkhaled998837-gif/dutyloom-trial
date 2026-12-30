"""An unknown heading code is refused the same way at every door.

Nine callers - the quote, five commands, two reports and the line import - each wrote the lookup
and its refusal out. One typo could be answered two different ways depending on which command the
broker reached for.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheStoreOwnsIt:
    def test_the_repo_names_the_code(self, repos: Repos) -> None:
        with pytest.raises(DutyloomError) as caught:
            repos.tariff.require_by_code("0000.00")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["code"] == "0000.00"


class TestEveryDoor:
    def test_tariff_show(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("tariff", "show", "0000.00").code == 2

    def test_tariff_set_duty(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("tariff", "set-duty", "0000.00", "--ad-valorem", "5%").code == 2

    def test_a_line_on_an_unknown_heading(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert (
            cli(
                "declaration",
                "add-line",
                "--declaration",
                number,
                "--heading",
                "0000.00",
                "--description",
                "Goods",
                "--quantity",
                "1",
                "--unit-price",
                "10",
                "--origin",
                "DE",
            ).code
            == 2
        )

    def test_a_licence_on_an_unknown_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "licence",
                "add",
                "--trader",
                "ACME",
                "--heading",
                "0000.00",
                "--authority",
                "AUTH",
                "--reference",
                "LIC-X",
                "--from",
                "2026-01-01",
                "--to",
                "2026-12-31",
            ).code
            == 2
        )

    def test_a_quota_on_an_unknown_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "quota",
                "open",
                "--heading",
                "0000.00",
                "--limit",
                "10",
                "--rate",
                "0%",
                "--from",
                "2026-01-01",
                "--to",
                "2026-12-31",
            ).code
            == 2
        )

    def test_a_quote_on_an_unknown_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("tariff", "quote", "--heading", "0000.00").code == 2

    def test_a_trend_on_an_unknown_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "heading-trend", "--heading", "0000.00").code == 2

    def test_the_line_import_refuses_it(
        self, cli: Callable[..., CliResult], make: Factories, tmp_path: object
    ) -> None:
        from pathlib import Path

        number = make.declaration()
        path = Path(str(tmp_path)) / "lines.csv"
        path.write_text(
            "heading,description,quantity,unit_price,origin\n0000.00,Goods,1,10,DE\n", encoding="utf-8"
        )
        assert cli("data", "import-lines", "--declaration", number, str(path)).code == 2

    def test_a_known_heading_is_still_answered(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("tariff", "show", "8471.30").code == 0
