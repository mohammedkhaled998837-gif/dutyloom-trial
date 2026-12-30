"""Which declarations took the room off a quota.

The utilisation report says how much of a quota is gone; this says who took it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _quota(cli: Callable[..., CliResult], *, limit: str = "1000") -> str:
    payload = _json(
        cli(
            "quota",
            "open",
            "--heading",
            "8471.30",
            "--from",
            "2026-01-01",
            "--to",
            "2026-12-31",
            "--limit",
            limit,
            "--rate",
            "0%",
        )
    )
    return str(payload["quota"])


def _declare(cli: Callable[..., CliResult], number: str, quantity: str = "10") -> None:
    created = cli("declaration", "create", "--number", number, "--shipment", "SHP-1", "--currency", "EUR")
    assert created.code == 0, created.text
    added = cli(
        "declaration",
        "add-line",
        "--declaration",
        number,
        "--heading",
        "8471.30",
        "--description",
        "Laptops",
        "--quantity",
        quantity,
        "--unit-price",
        "900",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text
    assert cli("declaration", "lodge", "--declaration", number).code == 0


class TestUsage:
    def test_an_untouched_quota_has_no_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        payload = _json(cli("quota", "usage", "--quota", quota_id))
        assert payload["lines"] == []
        assert payload["consumed_by_listed"] == "0"

    def test_the_declaration_that_used_it_is_listed(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli)
        _declare(cli, "DECL-1")
        payload = _json(cli("quota", "usage", "--quota", quota_id))
        assert len(payload["lines"]) == 1
        line = payload["lines"][0]
        assert line["declaration"] == "DECL-1"
        assert line["trader"] == "ACME"
        assert line["quantity"] == "10"

    def test_the_quantity_adds_up(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _declare(cli, "DECL-1", quantity="10")
        _declare(cli, "DECL-2", quantity="15")
        payload = _json(cli("quota", "usage", "--quota", quota_id))
        assert payload["consumed_by_listed"] == "25"

    def test_the_room_left_is_beside_the_lines(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        quota_id = _quota(cli, limit="100")
        _declare(cli, "DECL-1", quantity="10")
        payload = _json(cli("quota", "usage", "--quota", quota_id))
        assert payload["used_quantity"] == "10"
        assert payload["remaining"] == "90"

    def test_the_newest_use_comes_first(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _declare(cli, "DECL-1", quantity="5")
        _declare(cli, "DECL-2", quantity="5")
        payload = _json(cli("quota", "usage", "--quota", quota_id))
        declarations = [line["declaration"] for line in payload["lines"]]
        assert declarations[0] == "DECL-2"

    def test_the_limit_caps_the_list(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        quota_id = _quota(cli)
        _declare(cli, "DECL-1", quantity="5")
        _declare(cli, "DECL-2", quantity="5")
        payload = _json(cli("quota", "usage", "--quota", quota_id, "--limit", "1"))
        assert len(payload["lines"]) == 1

    def test_an_unknown_quota_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("quota", "usage", "--quota", "NOPE").code != 0
