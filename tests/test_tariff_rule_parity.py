"""One rule for a restricted heading, whichever door it comes through.

A restricted heading names the authority that issues its licence. The command kept the rule and the
schedule import kept its own copy; the rule now sits at the writer, so a heading cannot be created
without an authority by any path - including one nobody has written yet - and both doors still
answer the same way.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.conftest import CliResult
from tests.factories import Factories


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _add(cli: Callable[..., CliResult], code: str, *extra: str) -> CliResult:
    return cli(
        "tariff",
        "add",
        "--code",
        code,
        "--description",
        "Goods",
        "--unit",
        "kg",
        "--basis",
        "ad_valorem",
        "--ad-valorem",
        "5%",
        *extra,
    )


def _csv(tmp_path: Path, rows: str) -> Path:
    path = tmp_path / "schedule.csv"
    path.write_text(
        "code,description,unit,basis,ad_valorem_rate,restricted,licence_authority\n" + rows,
        encoding="utf-8",
    )
    return path


class TestTheCommand:
    def test_a_restricted_heading_without_an_authority_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _add(cli, "9999.10", "--restricted").code != 0

    def test_a_restricted_heading_with_an_authority_is_accepted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = _add(cli, "9999.11", "--restricted", "--licence-authority", "Ministry")
        assert added.code == 0, added.text

    def test_a_free_heading_needs_no_authority(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert _add(cli, "9999.12").code == 0


class TestTheImport:
    def test_a_row_without_an_authority_is_refused_and_named(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _csv(tmp_path, "9999.20,Goods,kg,ad_valorem,5%,true,\n")
        refused = cli("data", "import-tariff", str(path))
        assert refused.code != 0
        assert cli("tariff", "list", "--text", "9999.20").payload["rows"] == []

    def test_a_row_with_an_authority_loads(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _csv(tmp_path, "9999.50,Goods,kg,ad_valorem,5%,true,Ministry\n")
        payload = _json(cli("data", "import-tariff", str(path)))
        assert payload["created"] == 1
        assert cli("tariff", "list", "--text", "9999.50").payload["rows"] != []


class TestAHeadingNeedsTheRateItsBasisUses:
    """Defect 18: a missing rate was stored as zero, the same row an exemption is.

    A shipment worth ten thousand was cleared for nothing, lodged final, and nothing on the page
    said the rate had never been typed. The rate the basis needs is now asked for, and an
    exemption is written as 0% on purpose.
    """

    def _bare(self, cli: Callable[..., CliResult], *extra: str) -> CliResult:
        return cli(
            "tariff",
            "add",
            "--code",
            "8486.20",
            "--description",
            "Machines",
            "--unit",
            "pcs",
            "--basis",
            "ad_valorem",
            *extra,
        )

    def test_an_ad_valorem_heading_with_no_rate_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert self._bare(cli).code == 2

    def test_the_heading_is_not_stored_when_the_rate_is_missing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert self._bare(cli).code == 2
        listed = _json(cli("tariff", "list")).get("rows", [])
        assert not [row for row in listed if row.get("code") == "8486.20"], listed

    def test_an_exemption_is_written_as_zero_percent(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = self._bare(cli, "--ad-valorem", "0%")
        assert added.code == 0, added.text


class TestEveryBasisAsksForItsRate:
    """The same hole under every basis: a heading with no rate was stored as zero."""

    def _add(self, cli: Callable[..., CliResult], basis: str, *extra: str) -> CliResult:
        return cli(
            "tariff",
            "add",
            "--code",
            "8487.10",
            "--description",
            "Machines",
            "--unit",
            "pcs",
            "--basis",
            basis,
            *extra,
        )

    def test_a_specific_heading_with_no_amount_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert self._add(cli, "specific").code == 2

    def test_a_compound_heading_with_neither_part_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert self._add(cli, "compound_max").code == 2

    def test_a_compound_heading_with_only_one_part_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert self._add(cli, "compound_min", "--ad-valorem", "5%").code == 2

    def test_both_parts_together_are_accepted(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        added = self._add(cli, "compound_max", "--ad-valorem", "5%", "--specific", "2.00")
        assert added.code == 0, added.text


class TestMakingAHeadingFreeIsAskedFor:
    """A rate that was charged and is now zero is a decision, not a typo."""

    def test_setting_a_rate_to_zero_needs_the_word(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli(
            "tariff",
            "add",
            "--code",
            "8487.20",
            "--description",
            "Machines",
            "--unit",
            "pcs",
            "--basis",
            "ad_valorem",
            "--ad-valorem",
            "8%",
        )
        refused = cli("tariff", "set-duty", "8487.20", "--ad-valorem", "0%")
        assert refused.code == 2, refused.text
        allowed = cli("tariff", "set-duty", "8487.20", "--ad-valorem", "0%", "--confirm-free")
        assert allowed.code == 0, allowed.text


class TestAZeroChargeIsOnTheExceptionList:
    """The net under the rule: a free charge on goods worth something is visible somewhere."""

    def test_an_exempt_heading_shows_as_a_zero_duty_assessment(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], make: Factories
    ) -> None:
        cli(
            "tariff",
            "add",
            "--code",
            "8487.30",
            "--description",
            "Machines",
            "--unit",
            "pcs",
            "--basis",
            "ad_valorem",
            "--ad-valorem",
            "0%",
        )
        cli("declaration", "create", "--number", "DECL-9", "--shipment", "SHP-1", "--currency", "EUR")
        cli(
            "declaration",
            "add-line",
            "--declaration",
            "DECL-9",
            "--heading",
            "8487.30",
            "--description",
            "Machines",
            "--quantity",
            "10",
            "--unit-price",
            "900",
            "--origin",
            "DE",
        )
        lodged = cli("declaration", "lodge", "--declaration", "DECL-9")
        assert lodged.code == 0, lodged.text
        listed = _json(cli("report", "exceptions"))
        kinds = [row["kind"] for row in listed["rows"]]
        assert "zero_duty_assessment" in kinds, listed
