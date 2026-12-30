"""The evidence behind a licence renewal coming up.

The authority asks what the licence was used for, and the answer is the declarations that
cleared under it and the duty that came with them.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


class TestRenewalCases:
    def test_a_licence_inside_the_window_is_a_case(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "licence-renewals", "--within-days", "3650"))
        assert payload["cases"] == 1
        assert payload["rows"][0]["licence"] == "LIC-9"

    def test_a_window_too_short_leaves_it_out(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "licence-renewals", "--within-days", "0"))
        assert payload["cases"] == 0

    def test_the_case_names_the_trader_and_the_heading(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        row = _json(cli("report", "licence-renewals", "--within-days", "3650"))["rows"][0]
        assert row["trader"] == "ACME"
        assert row["heading"] == "2202.10"
        assert row["authority"]

    def test_a_licence_with_nothing_lodged_under_it_says_zero(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        row = _json(cli("report", "licence-renewals", "--within-days", "3650"))["rows"][0]
        assert row["declarations"] == 0
        assert row["duty"] == "$0.00"

    def test_a_lapsed_licence_is_still_a_case(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("report", "licence-renewals", "--within-days", "3650"))
        assert payload["rows"][0]["valid_to"]

    def test_a_negative_window_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("report", "licence-renewals", "--within-days", "-1").code != 0
