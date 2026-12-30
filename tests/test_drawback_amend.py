"""``drawback amend`` and ``drawback withdraw``: fixing and taking back a claim."""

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


def _claim(
    cli: Callable[..., CliResult],
    lodged: dict[str, str],
    *,
    reference: str | None = "EXP-1",
    window: int = 90,
) -> str:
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
    assert cli("config", "set-drawback", "--rate", "50%", "--window-days", str(window)).code == 0
    args = ["drawback", "open", "--assessment", lodged["assessment_id"]]
    if reference is not None:
        args += ["--export-reference", reference]
    opened = cli(*args)
    assert opened.code == 0, opened.text
    return str(opened.payload["claim"])


class TestAmendExportReference:
    def test_a_draft_claim_takes_the_right_reference(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged, reference="EXP-WRONG")
        amended = _json(cli("drawback", "amend", "--claim", claim, "--export-reference", "EXP-RIGHT"))
        assert amended["export_reference"] == "EXP-RIGHT"
        shown = _json(cli("drawback", "show", "--claim", claim))
        assert shown["export_reference"] == "EXP-RIGHT"

    def test_a_claim_with_no_reference_can_gain_one(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged, reference=None)
        assert _json(cli("drawback", "show", "--claim", claim))["ready"] is False
        _json(cli("drawback", "amend", "--claim", claim, "--export-reference", "EXP-LATE"))
        assert _json(cli("drawback", "show", "--claim", claim))["ready"] is True

    def test_a_submitted_claim_can_still_be_corrected(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        amended = _json(cli("drawback", "amend", "--claim", claim, "--export-reference", "EXP-2"))
        assert amended["export_reference"] == "EXP-2"
        assert amended["state"] == "submitted"

    def test_a_decided_claim_cannot_be_corrected(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "approve", "--claim", claim).code == 0
        result = cli("drawback", "amend", "--claim", claim, "--export-reference", "EXP-3")
        assert result.code != 0

    def test_a_blank_reference_is_refused(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        result = cli("drawback", "amend", "--claim", claim, "--export-reference", "   ")
        assert result.code != 0
        assert _json(cli("drawback", "show", "--claim", claim))["export_reference"] == "EXP-1"

    def test_an_unknown_claim_is_an_error(
        self, cli: Callable[..., CliResult], seeded: dict[str, str]
    ) -> None:
        result = cli("drawback", "amend", "--claim", "DBC-NOPE", "--export-reference", "EXP-9")
        assert result.code != 0


class TestWithdraw:
    def test_a_draft_claim_can_be_taken_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        withdrawn = _json(cli("drawback", "withdraw", "--claim", claim))
        assert withdrawn["state"] == "withdrawn"
        assert _json(cli("drawback", "show", "--claim", claim))["state"] == "withdrawn"

    def test_a_submitted_claim_can_be_taken_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert _json(cli("drawback", "withdraw", "--claim", claim))["state"] == "withdrawn"

    def test_an_approved_claim_cannot_be_taken_back(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "submit", "--claim", claim).code == 0
        assert cli("drawback", "approve", "--claim", claim).code == 0
        assert cli("drawback", "withdraw", "--claim", claim).code != 0

    def test_a_withdrawn_claim_is_no_longer_open(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged, window=5)
        before = _json(cli("report", "drawback"))
        assert before["open_count"] == 1
        assert before["at_risk"] != "$0.00"
        assert cli("drawback", "withdraw", "--claim", claim).code == 0
        after = _json(cli("report", "drawback"))
        assert after["open_count"] == 0
        assert after["at_risk"] == "$0.00"
        assert after["claims"] == []
        buckets = {bucket["state"]: bucket["count"] for bucket in after["states"]}  # type: ignore[index,union-attr]
        assert buckets["withdrawn"] == 1

    def test_a_withdrawn_claim_still_fails_its_state_check(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "withdraw", "--claim", claim).code == 0
        result = cli("drawback", "show", "--claim", claim, "--check")
        assert result.code == 1
        assert result.payload is not None
        assert result.payload["failed"] == ["claimable_state"]

    def test_the_list_can_be_narrowed_to_withdrawn_claims(
        self, cli: Callable[..., CliResult], lodged: dict[str, str]
    ) -> None:
        claim = _claim(cli, lodged)
        assert cli("drawback", "withdraw", "--claim", claim).code == 0
        listed = _json(cli("drawback", "list", "--state", "withdrawn"))
        assert listed["count"] == 1
        assert listed["rows"][0]["id"] == claim
