"""The ceiling report, the ceiling the trader holds and the duty he owes agree.

`report credit-ceiling` is what the broker reads before taking a large order, and the ceiling is
what `trader credit-limit` wrote. If the report and the record disagree, the broker either turns
away work the desk would take or promises room that is not there.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


class TestTheCeiling:
    def test_the_report_names_the_trader_and_the_ceiling(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        assert cli("trader", "credit-limit", "ACME", "--limit", "1000").code == 0
        report = cli("report", "credit-ceiling").payload
        assert report["rows"], report
        row = report["rows"][0]
        assert _cents(row["credit_limit"]) == 100_000
        assert _cents(row["exposure"]) == _cents(cli("trader", "duty", "ACME").payload["outstanding_total"])
        assert _cents(row["headroom"]) == 100_000 - _cents(row["exposure"])

    def test_a_trader_without_a_ceiling_is_not_in_the_list(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        report = cli("report", "credit-ceiling").payload
        assert report["rows"] == []
        assert report["without_ceiling"] == ["ACME"]
