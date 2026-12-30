"""``config unset``: clearing an override back to the default the program carries."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult

TAX_KEY = "assessment.tax_rate_bp"
FEE_KEY = "assessment.fee_per_line_cents"


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _settings(cli: Callable[..., CliResult]) -> dict[str, Any]:
    return _json(cli("config", "show"))


class TestUnset:
    def test_clearing_a_tax_rate_returns_it_to_the_default(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        before = _settings(cli)["tax_rate"]
        set_rate = cli("config", "set-tax-rate", "12%")
        assert set_rate.code == 0, set_rate.text
        payload = _json(cli("config", "unset", TAX_KEY))
        assert TAX_KEY in payload["cleared"]
        assert _settings(cli)["tax_rate"] == before

    def test_the_cleared_value_is_reported(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-fee", "2.50")
        payload = _json(cli("config", "unset", FEE_KEY))
        assert payload["count"] == 1
        assert next(iter(payload["cleared"].values())) == "250"
        assert payload["in_force"][FEE_KEY] is None

    def test_clearing_a_key_that_holds_nothing_is_an_answer(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        payload = _json(cli("config", "unset", TAX_KEY))
        assert payload["count"] == 0
        assert payload["absent"] == [TAX_KEY]

    def test_clearing_everything_removes_every_override(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-tax-rate", "12%")
        cli("config", "set-fee", "2.50")
        payload = _json(cli("config", "unset", "--all"))
        assert payload["count"] >= 2
        after = _json(cli("config", "unset", "--all"))
        assert after["count"] == 0

    def test_the_clear_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        cli("config", "set-tax-rate", "12%")
        _json(cli("config", "unset", TAX_KEY))
        trail = cli("audit", "list", "--limit", "50")
        assert trail.code == 0, trail.text
        assert TAX_KEY in trail.text


class TestRefusals:
    def test_an_unknown_key_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("config", "unset", "assessment.nonsense").code != 0

    def test_naming_a_key_and_all_together_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("config", "unset", TAX_KEY, "--all").code != 0

    def test_naming_neither_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("config", "unset").code != 0
