"""Copying a declaration onto a new shipment.

A broker enters the same goods week after week. Retyping the lines is where a
quantity or an origin gets mistyped, and the error only shows up in the assessment.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _shipment(cli: Callable[..., CliResult], reference: str = "SHP-2") -> None:
    added = cli(
        "shipment",
        "add",
        "--trader",
        "ACME",
        "--reference",
        reference,
        "--mode",
        "sea",
        "--port",
        "ALEX",
        "--arrival",
        "2026-04-01T09:00:00Z",
    )
    assert added.code == 0, added.text


def _clone(cli: Callable[..., CliResult], number: str = "DECL-2", shipment: str = "SHP-2") -> CliResult:
    return cli("declaration", "clone", "DECL-1", "--number", number, "--shipment", shipment)


class TestClone:
    def test_the_lines_come_across(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _shipment(cli)
        payload = _json(_clone(cli))
        assert len(payload["rows"][0]["lines"]) == 2

    def test_the_copy_is_a_draft(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _shipment(cli)
        payload = _json(_clone(cli))
        assert payload["rows"][0]["state"] == "draft"

    def test_the_header_travels_with_it(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _shipment(cli)
        payload = _json(_clone(cli))
        row = payload["rows"][0]
        original = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert row["currency"] == original["currency"]
        assert row["freight"] == original["freight"]
        assert row["insurance"] == original["insurance"]

    def test_the_copy_points_back_at_the_original(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _shipment(cli)
        payload = _json(_clone(cli))
        assert payload["copied_from"] == "DECL-1"
        assert payload["rows"][0]["notes"] == "copied from DECL-1"

    def test_the_original_is_untouched(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _shipment(cli)
        assert _clone(cli).code == 0
        original = _json(cli("declaration", "show", "--declaration", "DECL-1"))["rows"][0]
        assert original["state"] == "assessed"
        assert len(original["lines"]) == 2

    def test_the_copy_can_be_lodged(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _shipment(cli)
        assert _clone(cli).code == 0
        assert cli("declaration", "lodge", "--declaration", "DECL-2").code == 0

    def test_the_copy_is_on_the_audit_trail(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        _shipment(cli)
        assert _clone(cli).code == 0
        payload = _json(cli("audit", "list", "--entity", "declaration"))
        assert any(row["action"] == "clone" for row in payload["rows"])


class TestRefusals:
    def test_a_taken_number_is_refused(self, cli: Callable[..., CliResult], lodged: dict[str, str]) -> None:
        _shipment(cli)
        assert _clone(cli, number="DECL-1").code != 0

    def test_an_unknown_source_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _shipment(cli)
        assert cli("declaration", "clone", "NOPE", "--number", "DECL-9", "--shipment", "SHP-2").code != 0

    def test_an_unknown_shipment_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert _clone(cli, shipment="NOPE").code != 0
