"""Every listing refuses a limit below one the same way.

Twenty commands take a ``--limit`` and each wrote the refusal out. A bad number now gets one
answer, and the answer names the flag.
"""

from __future__ import annotations

from collections.abc import Callable

import click
import pytest

from dutyloom.cli.common import require_limit
from tests.conftest import CliResult


class TestTheRule:
    def test_zero_is_refused(self) -> None:
        with pytest.raises(click.BadParameter):
            require_limit(0)

    def test_a_negative_limit_is_refused(self) -> None:
        with pytest.raises(click.BadParameter):
            require_limit(-5)

    def test_one_is_enough(self) -> None:
        assert require_limit(1) == 1

    def test_the_refusal_names_the_flag(self) -> None:
        with pytest.raises(click.BadParameter) as caught:
            require_limit(0)
        assert "limit" in str(caught.value)


class TestEveryListing:
    def test_a_report_list(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("report", "debt", "--limit", "0").code == 2

    def test_an_export(self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: object) -> None:
        from pathlib import Path as _Path

        target = _Path(str(tmp_path)) / "out.csv"
        assert cli("data", "export-certificates", str(target), "--limit", "0").code == 2

    def test_the_payment_find(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("payment", "find", "--limit", "0").code == 2

    def test_a_good_limit_still_works(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("tariff", "list", "--limit", "5").code == 0
