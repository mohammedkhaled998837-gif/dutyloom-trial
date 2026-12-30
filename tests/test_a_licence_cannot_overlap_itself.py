"""Two licences from one authority for one heading on the same day are an ambiguity.

Whichever the lodgement reads decides the reference the line must cite, and the answer would
depend on the order the rows came back. The second one is refused, naming the licence in the way.
A second authority licensing the same heading is ordinary, and still allowed.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.conftest import CliResult


def _add(
    cli: Callable[..., CliResult],
    reference: str,
    *,
    authority: str = "GOEIC",
    valid_from: str = "2026-01-01",
    valid_to: str = "2026-12-31",
) -> CliResult:
    return cli(
        "licence",
        "add",
        "--trader",
        "ACME",
        "--heading",
        "8471.30",
        "--authority",
        authority,
        "--reference",
        reference,
        "--from",
        valid_from,
        "--to",
        valid_to,
    )


class TestOverlappingLicences:
    def test_a_second_one_from_the_same_authority_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _add(cli, "LIC-1").code == 0
        second = _add(cli, "LIC-2", valid_from="2026-06-01", valid_to="2027-06-01")
        said = capsys.readouterr()
        assert second.code == 2, said.err
        assert "LIC-1" in said.err, "the refusal did not name the licence in the way"

    def test_a_licence_that_starts_the_day_after_is_fine(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _add(cli, "LIC-1").code == 0
        assert _add(cli, "LIC-2", valid_from="2027-01-01", valid_to="2027-12-31").code == 0

    def test_a_second_authority_may_licence_the_same_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _add(cli, "LIC-1").code == 0
        assert _add(cli, "LIC-2", authority="MoT").code == 0

    def test_a_revoked_licence_stops_blocking(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _add(cli, "LIC-1").code == 0
        listed = cli("licence", "list").payload
        assert listed is not None
        row = next(row for row in listed["rows"] if row["reference"] == "LIC-1")
        assert cli("licence", "revoke", "--licence", row["id"], "--reason", "superseded").code == 0
        assert _add(cli, "LIC-2").code == 0
