"""The three interest-waiver commands start from the same assessment, refused once."""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


class TestTheRefusal:
    def test_waiving_on_a_draft_is_refused(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert (
            cli(
                "declaration",
                "waive-interest",
                "--declaration",
                number,
                "--reason",
                "customer asked",
            ).code
            != 0
        )

    def test_renewing_on_a_draft_is_refused(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert (
            cli(
                "declaration",
                "renew-interest-waiver",
                "--declaration",
                number,
                "--until",
                "2026-06-30",
                "--reason",
                "extended",
            ).code
            != 0
        )

    def test_revoking_on_a_draft_is_refused(self, cli: Callable[..., CliResult], make: Factories) -> None:
        number = make.declaration()
        assert (
            cli(
                "declaration",
                "revoke-interest-waiver",
                "--declaration",
                number,
                "--reason",
                "reversed",
            ).code
            != 0
        )

    def test_waiving_on_an_assessed_declaration_works(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        number = make.lodged()
        assert (
            cli(
                "declaration",
                "waive-interest",
                "--declaration",
                number,
                "--reason",
                "customer asked",
            ).code
            == 0
        )
