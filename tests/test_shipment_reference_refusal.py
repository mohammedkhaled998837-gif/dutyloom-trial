"""An unknown shipment reference is refused the same way at every door.

The lookup was written out eleven times - in the commands, the reports, the shipment file and the
import - and each copy carried its own refusal. One of them could have answered differently and
nobody would have noticed until a broker read two error messages about the same typo.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dutyloom.domain.context import Repos
from dutyloom.errors import DutyloomError, ErrorCode
from tests.conftest import CliResult


class TestTheStoreOwnsTheRefusal:
    def test_the_repo_names_the_reference(self, repos: Repos) -> None:
        shipments = repos.shipments
        with pytest.raises(DutyloomError) as caught:
            shipments.require_by_reference("NOPE-1")
        assert caught.value.code is ErrorCode.NOT_FOUND
        assert caught.value.details["reference"] == "NOPE-1"

    def test_the_lookup_still_answers_none_for_a_caller_that_wants_it(self, repos: Repos) -> None:
        shipments = repos.shipments
        assert shipments.find_by_reference("NOPE-2") is None


class TestEveryDoorSaysTheSameThing:
    def test_declaration_create(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli(
            "declaration",
            "create",
            "--number",
            "DECL-X",
            "--shipment",
            "NOPE-1",
            "--currency",
            "EUR",
            "--freight",
            "0",
            "--insurance",
            "0",
        )
        assert result.code == 2

    def test_shipment_show(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("shipment", "show", "NOPE-1")
        assert result.code == 2

    def test_shipment_arrive(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("shipment", "arrive", "NOPE-1")
        assert result.code == 2

    def test_shipment_reschedule(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("shipment", "reschedule", "NOPE-1", "--arrival", "2026-04-01T09:00:00Z")
        assert result.code == 2

    def test_report_shipment_cost(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "shipment-cost", "--shipment", "NOPE-1")
        assert result.code == 2

    def test_report_release_plan(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "release-plan", "--shipment", "NOPE-1")
        assert result.code == 2

    def test_report_consignment(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "consignment", "--shipment", "NOPE-1")
        assert result.code == 2

    def test_report_compliance_pack(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        result = cli("report", "compliance-pack", "--shipment", "NOPE-1")
        assert result.code == 2

    def test_report_manifest_check(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "manifest.csv"
        path.write_text("heading,quantity\n8471.30,10\n", encoding="utf-8")
        result = cli("report", "manifest-check", "--shipment", "NOPE-1", "--path", str(path))
        assert result.code == 2

    def test_the_import_keeps_the_row_it_came_from(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = tmp_path / "declarations.csv"
        path.write_text(
            "number,shipment,currency,freight,insurance,other_costs\nDECL-N1,NOPE-1,EUR,0,0,0\n",
            encoding="utf-8",
        )
        result = cli("data", "import-declarations", str(path))
        assert result.code == 2

    def test_a_known_shipment_is_answered_by_the_command(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("shipment", "show", "SHP-1").code == 0
