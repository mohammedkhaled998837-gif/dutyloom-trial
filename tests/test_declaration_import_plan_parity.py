"""The declaration import's plan is the import, undone.

A plan that did not run the service could not know the trader is on hold or that a currency has no
rate on the day, so it promised rows the run then refused. The dry run now creates them and rolls
back.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _csv(tmp_path: Path, rows: str) -> Path:
    path = tmp_path / "declarations.csv"
    path.write_text("number,shipment,currency,freight,insurance,other_costs\n" + rows, encoding="utf-8")
    return path


class TestPlanMatchesRun:
    def test_the_plan_creates_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _csv(tmp_path, "DECL-N1,SHP-1,EUR,0,0,0\n")
        payload = _json(cli("data", "import-declarations", str(path), "--dry-run"))
        assert payload["would_create"] == 1
        assert cli("declaration", "show", "--declaration", "DECL-N1").code != 0

    def test_the_plan_refuses_a_trader_on_hold(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        assert cli("trader", "hold", "ACME", "--reason", "unpaid fees").code == 0
        path = _csv(tmp_path, "DECL-N1,SHP-1,EUR,0,0,0\n")
        assert cli("data", "import-declarations", str(path), "--dry-run").code != 0

    def test_the_plan_and_the_run_agree_on_the_count(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _csv(tmp_path, "DECL-N1,SHP-1,EUR,0,0,0\nDECL-N2,SHP-1,EUR,0,0,0\n")
        plan = _json(cli("data", "import-declarations", str(path), "--dry-run"))
        run = _json(cli("data", "import-declarations", str(path)))
        assert plan["would_create"] == run["created"]

    def test_the_plan_names_the_rows_it_would_create(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _csv(tmp_path, "DECL-N1,SHP-1,EUR,0,0,0\n")
        row = _json(cli("data", "import-declarations", str(path), "--dry-run"))["rows"][0]
        assert row["number"] == "DECL-N1"

    def test_a_number_already_in_the_book_is_refused_by_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _csv(tmp_path, "DECL-N1,SHP-1,EUR,0,0,0\n")
        assert cli("data", "import-declarations", str(path)).code == 0
        assert cli("data", "import-declarations", str(path), "--dry-run").code != 0
