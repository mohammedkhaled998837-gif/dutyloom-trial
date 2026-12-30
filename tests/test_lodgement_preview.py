"""``declaration lodge --dry-run``: the checks, the charge and the quota, without writing."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _draft(cli: Callable[..., CliResult], quantity: str = "2", number: str = "DECL-P") -> None:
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
        "Laptop",
        "--quantity",
        quantity,
        "--unit-price",
        "100",
        "--origin",
        "DE",
    )
    assert added.code == 0, added.text


def _quota(cli: Callable[..., CliResult], limit: str = "1000") -> None:
    opened = cli(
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
    assert opened.code == 0, opened.text


class TestPreview:
    def test_a_ready_draft_would_lodge(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        assert payload["would_lodge"] is True
        assert payload["ready"] is True

    def test_the_charge_is_the_same_one_the_lodge_would_raise(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        preview = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        lodged = _json(cli("declaration", "lodge", "--declaration", "DECL-P"))
        assert preview["charge"]["totals"]["total"] == lodged["totals"]["total"]

    def test_nothing_is_written(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        _draft(cli)
        _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        shown = _json(cli("declaration", "show", "--declaration", "DECL-P"))["rows"][0]
        assert shown["state"] == "draft"
        assert shown["assessments"] == []

    def test_the_checks_are_the_readiness_list(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _draft(cli)
        payload = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        assert payload["checks"]["checks"]

    def test_quota_shows_what_the_lines_would_draw(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, "1000")
        _draft(cli, quantity="2")
        payload = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        row = payload["quota"][0]
        assert row["heading"] == "8471.30"
        assert row["available"] == "1,000"
        assert row["short"] is False

    def test_a_short_quota_is_a_warning_not_a_refusal(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        """The lodge charges the part that fits inside the quota and the rest at the heading rate.

        The preview used to say `would_lodge: false` here, which promised a refusal the lodge never
        gave: a broker was told the file would not go through and then watched it go through.
        """
        _quota(cli, "1")
        _draft(cli, quantity="5")
        payload = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        assert payload["quota_short"] is True
        assert payload["would_lodge"] is True
        assert cli("declaration", "lodge", "--declaration", "DECL-P").code == 0

    def test_the_preview_does_not_consume_the_quota(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        _quota(cli, "1000")
        _draft(cli, quantity="2")
        first = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        second = _json(cli("declaration", "lodge", "--declaration", "DECL-P", "--dry-run"))
        assert first["quota"][0]["available"] == "1,000"
        assert second["quota"][0]["available"] == "1,000"


class TestRefusals:
    def test_a_lodged_declaration_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        assert cli("declaration", "lodge", "--declaration", "DECL-1", "--dry-run").code != 0

    def test_an_unknown_declaration_is_refused(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        assert cli("declaration", "lodge", "--declaration", "NOPE", "--dry-run").code != 0
