"""The reports that add money up add it to the same figure the ledger holds.

Forecast, duty by declaration and month close each answer a different question about the same
money. Each of them has to land on the outstanding balance the ageing report shows, or the broker
quotes a total the collector cannot find.
"""

from __future__ import annotations

from collections.abc import Callable

from tests.conftest import CliResult
from tests.factories import Factories


def _cents(text: object) -> int:
    return round(float(str(text).replace("$", "").replace(",", "")) * 100)


def _outstanding(cli: Callable[..., CliResult]) -> int:
    return _cents(cli("report", "aging").payload["total_outstanding"])


class TestTheSums:
    def test_the_forecast_starts_from_the_outstanding_balance(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        forecast = cli("report", "forecast").payload
        assert _cents(forecast["total"]) == _outstanding(cli)

    def test_duty_by_declaration_adds_up_to_the_balance(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        make.lodged("DECL-2")
        report = cli("report", "duty-by-declaration").payload
        assert report["rows"], report
        total = sum(_cents(row.get("duty", row.get("total", 0))) for row in report["rows"])
        assert total == _outstanding(cli)

    def test_the_month_close_agrees_with_the_ageing_report(
        self, cli: Callable[..., CliResult], make: Factories
    ) -> None:
        make.lodged()
        # The month the declaration was lodged in, read from the ageing row rather than assumed:
        # the suite's clock is not the wall clock the assessment records.
        lodged_at = str(cli("report", "aging").payload["rows"][0]["lodged_at"])
        close = cli("report", "month-close", "--month", lodged_at[:7]).payload
        assert _cents(close["outstanding"]["total"]) == _outstanding(cli)
