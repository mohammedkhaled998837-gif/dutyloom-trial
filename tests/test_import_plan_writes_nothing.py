"""An import reads a file the broker chose, so the check has to happen before the rows land.

Both import doors promise all-or-nothing; a preview that inserted half a file and then rolled back
would leave the sequence counters and the audit trail behind. The fingerprint catches that.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import CliResult

SCHEDULE = "code,description,unit,basis,rate\n8471.30,Laptops,pcs,ad_valorem,8%\n"


def test_a_tariff_import_plans_without_importing(
    seeded: dict[str, str],
    tmp_path: Path,
    database: Path,
    db_fingerprint: Callable[[Path], str],
    cli: Callable[..., CliResult],
) -> None:
    source = tmp_path / "schedule.csv"
    source.write_text(SCHEDULE, encoding="utf-8")
    before = db_fingerprint(database)
    result = cli("data", "import-tariff", str(source), "--dry-run")
    assert result.code in (0, 2), result.text
    assert db_fingerprint(database) == before
