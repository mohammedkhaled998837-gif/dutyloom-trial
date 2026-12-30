"""Licences, programs and quotas keep their own rules through a whole lifecycle.

Each register decides whether a line may claim something: a licence lets a restricted line through,
a program lowers its rate, a quota holds its room. The tests below walk each one to its end state
and check the answer the desk would give.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _licence_id(cli: Callable[..., CliResult], reference: str) -> str:
    for row in cli("licence", "list").payload["rows"]:
        if row["reference"] == reference:
            return str(row["id"])
    raise AssertionError(f"no licence {reference}")


class TestLicences:
    def test_extending_moves_the_last_day_and_revoking_ends_it(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        licence = _licence_id(cli, make.licence())
        assert cli("licence", "extend", "--licence", licence, "--to", "2027-06-30").code == 0
        assert cli("licence", "show", "--licence", licence).payload["rows"][0]["valid_to"] == "2027-06-30"
        assert cli("licence", "revoke", "--licence", licence, "--reason", "withdrawn").code == 0
        shown = cli("licence", "show", "--licence", licence).payload["rows"][0]
        assert shown["revoked_at"] is not None

    def test_a_renewed_licence_is_a_new_reference(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        licence = _licence_id(cli, make.licence(reference="LIC-A"))
        assert (
            cli(
                "licence",
                "renew",
                "--licence",
                licence,
                "--reference",
                "LIC-B",
                "--from",
                "2027-01-01",
                "--to",
                "2027-12-31",
            ).code
            == 0
        )
        references = [row["reference"] for row in cli("licence", "list").payload["rows"]]
        assert "LIC-B" in references


class TestPrograms:
    def test_deactivating_stops_it_granting_and_activating_restores_it(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        code = make.program()
        assert cli("program", "deactivate", code).code == 0
        assert cli("program", "show", code).payload["rows"][0]["active"] is False
        assert cli("program", "activate", code).code == 0
        assert cli("program", "show", code).payload["rows"][0]["active"] is True

    def test_extending_moves_the_agreement_end(self, cli: Callable[..., CliResult], make: Factories) -> None:
        code = make.program()
        assert cli("program", "extend", code, "--to", "2027-12-31").code == 0
        assert cli("program", "show", code).payload["rows"][0]["valid_to"] == "2027-12-31"


class TestQuotas:
    def test_closing_stops_room_and_reopening_restores_it(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30", limit="10")
        assert cli("quota", "close", quota).code == 0
        assert cli("quota", "show", "--quota", quota).payload["rows"][0]["state"] == "closed"
        assert cli("quota", "reopen", "--quota", quota, "--reason", "mistake").code == 0
        assert cli("quota", "show", "--quota", quota).payload["rows"][0]["state"] == "open"

    def test_releasing_more_than_was_used_is_refused(
        self, cli: Callable[..., CliResult], make: Factories, seeded: dict[str, str]
    ) -> None:
        quota = make.quota("8471.30", limit="10")
        assert cli("quota", "release", "--quota", quota, "--quantity", "5", "--reason", "wrong").code == 2
        shown = cli("quota", "show", "--quota", quota).payload["rows"][0]
        assert shown["used_quantity"] == "0"
