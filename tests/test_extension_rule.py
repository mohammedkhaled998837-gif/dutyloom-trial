"""An extension moves the last day forward, whichever document is being extended.

A licence, a quota and a preference program are extended when the authority reissues them, and all
three wrote the same rule out. It now lives beside the period rule it extends.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import pytest

from dutyloom.domain.validation import require_extension
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRule:
    def test_a_later_day_is_accepted(self) -> None:
        require_extension(date(2026, 12, 31), date(2027, 12, 31), field="X", subject="licence")

    def test_the_same_day_is_refused(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_extension(date(2026, 12, 31), date(2026, 12, 31), field="X", subject="licence")
        assert caught.value.code is ErrorCode.INVALID_INPUT

    def test_an_earlier_day_is_refused(self) -> None:
        with pytest.raises(DutyloomError):
            require_extension(date(2026, 12, 31), date(2026, 6, 30), field="X", subject="quota")

    def test_the_refusal_names_the_current_and_requested_day(self) -> None:
        with pytest.raises(DutyloomError) as caught:
            require_extension(date(2026, 12, 31), date(2026, 6, 30), field="Q-1", subject="quota")
        assert caught.value.details["current"] == "2026-12-31"
        assert caught.value.details["requested"] == "2026-06-30"
        assert caught.value.details["quota"] == "Q-1"


class TestEveryDocument:
    def test_a_licence_extension_moves_forward(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licences = cli("licence", "find", "LIC-9").payload
        assert licences is not None
        licence_id = str(licences["rows"][0]["id"])
        assert cli("licence", "extend", "--licence", licence_id, "--to", "2027-12-31").code == 0

    def test_a_licence_extension_backwards_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        licences = cli("licence", "find", "LIC-9").payload
        assert licences is not None
        licence_id = str(licences["rows"][0]["id"])
        assert cli("licence", "extend", "--licence", licence_id, "--to", "2026-06-30").code != 0

    def test_a_quota_extension_backwards_is_refused(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        quota = make.quota("8471.30", end="2026-12-31")
        assert cli("quota", "extend", "--quota", quota, "--to", "2026-06-30").code != 0

    def test_a_quota_extension_moves_forward(self, cli: Callable[..., CliResult], make: Factories) -> None:
        quota = make.quota("8471.30", end="2026-12-31")
        assert cli("quota", "extend", "--quota", quota, "--to", "2027-12-31").code == 0

    def test_a_program_extension_backwards_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "program",
                "add",
                "--code",
                "EXT-1",
                "--name",
                "Extension test",
                "--agreement",
                "Test agreement",
                "--reduced-rate",
                "0%",
                "--origins",
                "DE",
                "--valid-from",
                "2026-01-01",
                "--valid-to",
                "2026-12-31",
                "--no-certificate",
            ).code
            == 0
        )
        assert cli("program", "extend", "EXT-1", "--to", "2026-06-30").code != 0

    def test_a_program_extension_moves_forward(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert (
            cli(
                "program",
                "add",
                "--code",
                "EXT-2",
                "--name",
                "Extension test",
                "--agreement",
                "Test agreement",
                "--reduced-rate",
                "0%",
                "--origins",
                "DE",
                "--valid-from",
                "2026-01-01",
                "--valid-to",
                "2026-12-31",
                "--no-certificate",
            ).code
            == 0
        )
        assert cli("program", "extend", "EXT-2", "--to", "2027-12-31").code == 0
