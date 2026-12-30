"""Putting a withdrawn drawback claim back in the queue.

A claim is withdrawn because something was missing or wrong, and the missing thing
arrives. Reopening keeps one claim against one assessment; opening a second would
leave the first reading as taken back for ever.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dutyloom.clock import UTC
from tests.conftest import CliResult


def _json(result: CliResult) -> dict[str, Any]:
    assert result.code == 0, result.text
    assert result.payload is not None
    return result.payload


def _claim(cli: Callable[..., CliResult], lodged: dict[str, str], reference: str = "EXP-1") -> str:
    paid = cli(
        "payment",
        "record",
        "--trader",
        "ACME",
        "--amount",
        lodged["total"].lstrip("$"),
        "--method",
        "transfer",
        "--received-at",
        datetime.now(tz=UTC).isoformat(),
    )
    assert paid.code == 0, paid.text
    assert cli("config", "set-drawback", "--rate", "50%", "--window-days", "90").code == 0
    opened = cli(
        "drawback",
        "open",
        "--assessment",
        lodged["assessment_id"],
        "--export-reference",
        reference,
    )
    assert opened.code == 0, opened.text
    return str(opened.payload["claim"])


def _withdrawn(cli: Callable[..., CliResult], lodged: dict[str, str]) -> str:
    claim = _claim(cli, lodged)
    assert cli("drawback", "withdraw", "--claim", claim).code == 0
    return claim


class TestReopen:
    def test_a_withdrawn_claim_comes_back_as_a_draft(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        reopened = _json(cli("drawback", "reopen", "--claim", claim))
        assert reopened["state"] == "draft"

    def test_the_claim_keeps_its_export_reference(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        reopened = _json(cli("drawback", "reopen", "--claim", claim))
        assert reopened["export_reference"] == "EXP-1"

    def test_a_reopened_claim_can_be_filed(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        assert cli("drawback", "reopen", "--claim", claim).code == 0
        assert cli("drawback", "submit", "--claim", claim).code == 0

    def test_a_reopened_claim_can_be_corrected(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _withdrawn(cli, lodged)
        assert cli("drawback", "reopen", "--claim", claim).code == 0
        assert cli("drawback", "amend", "--claim", claim, "--export-reference", "EXP-2").code == 0


class TestRefusals:
    def test_an_open_claim_is_not_reopened(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "reopen", "--claim", claim).code != 0

    def test_a_rejected_claim_does_not_reopen(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "reject", "--claim", claim).code == 0
        assert cli("drawback", "reopen", "--claim", claim).code != 0

    def test_a_paid_claim_does_not_reopen(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "approve", "--claim", claim).code == 0
        assert cli("drawback", "pay", "--claim", claim).code == 0
        assert cli("drawback", "reopen", "--claim", claim).code != 0

    def test_an_unknown_claim_is_refused(self, cli: Callable[..., CliResult], seeded: dict[str, str]) -> None:
        assert cli("drawback", "reopen", "--claim", "dbc-NOPE").code != 0
