"""A bond's room moves in one direction: deferred, settled, then closed.

The room a facility has left is what lets a declaration be lodged against it, so each step is
checked against the number the desk reads back rather than against a second calculation.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _bond(cli: Callable[..., CliResult], reference: str) -> dict[str, Any]:
    return cli("bond", "show", reference).payload["rows"][0]


class TestTheRoom:
    def test_a_deferral_moves_the_used_figure(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond(limit="1000")
        assert _cents(_bond(cli, reference)["used"]) == 0
        assert (
            cli(
                "bond",
                "defer",
                "--bond",
                reference,
                "--declaration",
                lodged["declaration"],
                "--amount",
                "400",
            ).code
            == 0
        )
        shown = _bond(cli, reference)
        assert _cents(shown["used"]) == 40_000
        assert _cents(shown["available"]) == 60_000

    def test_settling_gives_the_room_back(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond(limit="1000")
        cli("bond", "defer", "--bond", reference, "--declaration", lodged["declaration"], "--amount", "400")
        assert cli("bond", "settle", "--bond", reference, "--amount", "400").code == 0
        shown = _bond(cli, reference)
        assert _cents(shown["used"]) == 0
        assert _cents(shown["available"]) == 100_000

    def test_a_deferral_over_the_limit_is_refused(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond(limit="100")
        assert (
            cli(
                "bond",
                "defer",
                "--bond",
                reference,
                "--declaration",
                lodged["declaration"],
                "--amount",
                "500",
            ).code
            == 2
        )
        assert _cents(_bond(cli, reference)["used"]) == 0

    def test_a_closed_bond_refuses_a_deferral(
        self, cli: Callable[..., CliResult], make: Factories, lodged: dict[str, str]
    ) -> None:
        reference = make.bond(limit="1000")
        assert cli("bond", "close", reference, "--reason", "not needed").code == 0
        assert (
            cli(
                "bond",
                "defer",
                "--bond",
                reference,
                "--declaration",
                lodged["declaration"],
                "--amount",
                "10",
            ).code
            == 2
        )
