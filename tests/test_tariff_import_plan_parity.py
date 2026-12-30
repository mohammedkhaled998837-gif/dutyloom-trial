"""The tariff import's plan is the import, undone.

The plan used to parse the rows and stop, which is a second reading of the schedule: a row the
store refuses on the way in was promised by the plan. The dry run now creates every row inside a
savepoint and reports what the create made.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code in (0, 1), result.text
    assert result.payload is not None
    return result.payload


def _schedule(tmp_path: Path, rows: str) -> Path:
    path = tmp_path / "schedule.csv"
    path.write_text("code,description,unit,basis,ad_valorem_rate,specific_rate\n" + rows, encoding="utf-8")
    return path


class TestThePlanIsTheImport:
    def test_the_plan_creates_nothing(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _schedule(tmp_path, "9999.99,Plan only,kg,ad_valorem,5%,\n")
        plan = _json(cli("data", "import-tariff", str(path), "--dry-run"))
        assert plan["planned"] == ["9999.99"]
        assert cli("tariff", "show", "9999.99").code != 0

    def test_the_plan_and_the_run_agree_on_the_count(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _schedule(tmp_path, "9999.98,One,kg,ad_valorem,5%,\n9999.97,Two,kg,ad_valorem,7%,\n")
        plan = _json(cli("data", "import-tariff", str(path), "--dry-run"))
        run = _json(cli("data", "import-tariff", str(path)))
        assert len(plan["planned"]) == run["created"] == 2

    def test_a_heading_already_in_the_book_is_skipped_by_both(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _schedule(tmp_path, "8471.30,Already there,kg,ad_valorem,5%,\n")
        plan = _json(cli("data", "import-tariff", str(path), "--dry-run"))
        assert plan["planned"] == []
        assert plan["skipped"][0]["row"] == 2

    def test_a_row_the_store_refuses_is_refused_by_the_plan(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _schedule(tmp_path, "9999.96,Bad rate,kg,ad_valorem,not-a-rate,\n")
        assert cli("data", "import-tariff", str(path), "--dry-run").code != 0
        assert cli("data", "import-tariff", str(path)).code != 0

    def test_the_plan_leaves_no_heading_behind(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _schedule(tmp_path, "9999.95,Gone,kg,ad_valorem,5%,\n")
        cli("data", "import-tariff", str(path), "--dry-run")
        listing = _json(cli("tariff", "list", "--limit", "500"))
        codes = [row["code"] for row in listing["rows"]]
        assert "9999.95" not in codes

    def test_a_real_import_still_lands(
        self, cli: Callable[..., CliResult], seeded: dict[str, str], tmp_path: Path
    ) -> None:
        path = _schedule(tmp_path, "9999.94,Real,kg,ad_valorem,5%,\n")
        assert _json(cli("data", "import-tariff", str(path)))["created"] == 1
        assert cli("tariff", "show", "9999.94").code == 0
